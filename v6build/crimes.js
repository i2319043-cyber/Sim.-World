    // =========================================================================
    // 5y. ПРЕСТУПЛЕНИЯ КАК ДЕЙСТВИЕ В МИРЕ
    // =========================================================================
    // До этого криминал был статистикой: раз в ~4 тика человек «уходил на
    // crime», ему росло wanted, а жертва тихо теряла деньги в таблице. Никто
    // никуда не шёл, ничего не происходило на глазах.
    //
    // Теперь преступление — последовательность шагов в мире:
    //   замысел → подход к жертве/дому → сцена (удар, взлом, удар в спину) →
    //   исход (украл, ранил, убил) → побег или стражники и суд.
    // Каждый шаг виден: точка сцены на карте, знак над головой, запись с
    // именами и местом, память у жертвы и свидетелей.
    //
    // Насилие ограничено возрастом: жертвами насилия и разбоя бывают только
    // взрослые. Убийство доступно, но редко: без повода и без оружия его не
    // бывает, а после него община ищет убийцу.

    const CRIME_KINDS = {
        theft:    { k: 'theft',    ic: '🕏', name: 'кража',           w: 1.0, min: 0, weight: 34, dur: 70,
                    needClose: 26, needWeapon: 0, consent: false, adultsOnly: false },
        burglary: { k: 'burglary', ic: '🏚️', name: 'взлом дома',      w: 1.6, min: 0, weight: 18, dur: 120,
                    needClose: 34, needWeapon: 0, consent: false, adultsOnly: false },
        mugging:  { k: 'mugging',  ic: '🔪', name: 'разбой',          w: 2.2, min: 0, weight: 14, dur: 60,
                    needClose: 22, needWeapon: 0, consent: false, adultsOnly: true },
        assault:  { k: 'assault',  ic: '✊', name: 'избиение',        w: 1.8, min: 0, weight: 13, dur: 50,
                    needClose: 20, needWeapon: 0, consent: false, adultsOnly: true },
        rape:     { k: 'rape',     ic: '⚠️', name: 'насилие',         w: 3.6, min: 0.55, weight: 5, dur: 80,
                    needClose: 18, needWeapon: 1, consent: false, adultsOnly: true },
        murder:   { k: 'murder',   ic: '🗡️', name: 'убийство',        w: 5.0, min: 0.72, weight: 4, dur: 55,
                    needClose: 16, needWeapon: 1, consent: false, adultsOnly: true }
    };
    // Порядок наказаний: чем тяжелее, тем дольше суд и тем выше розыск.
    const CRIME_ORDER = ['theft', 'burglary', 'mugging', 'assault', 'rape', 'murder'];
    // Кровная месть — не преступление из корысти, а расплата. Отдельный
    // «вид», чтобы не путать статистику и чтобы у неё была своя формулировка.
    const CRIME_VENDETTA = {
        k: 'vendetta', ic: '🩸', name: 'кровная месть', w: 0, min: 0, weight: 0, dur: 60,
        needClose: 18, needWeapon: 0, consent: false, adultsOnly: true
    };
    const crimeKind = (k) => (k === 'vendetta' ? CRIME_VENDETTA : CRIME_KINDS[k]) || CRIME_KINDS.theft;

    function crimeInit() {
        if (!Array.isArray(sim.crimeLog)) sim.crimeLog = [];
        if (!sim.crimeStats) sim.crimeStats = { theft: 0, burglary: 0, mugging: 0, assault: 0, rape: 0, murder: 0 };
        if (sim.crimeEffects === undefined) sim.crimeEffects = [];
        if (!Array.isArray(sim.prisoners)) sim.prisoners = [];
        // Убитые уходят из sim.people на cullDead — а родне нужен сам факт
        // смерти и виновник. Держим короткий список последних убитых.
        if (!Array.isArray(sim.crimeDead)) sim.crimeDead = [];
        if (sim.crimeStats && sim.crimeStats.escape === undefined) sim.crimeStats.escape = 0;
        if (sim.crimeStats && sim.crimeStats.courts === undefined) sim.crimeStats.courts = 0;
        if (!Array.isArray(sim.courtCases)) sim.courtCases = [];
    }

    // Насколько человек вообще склонен к преступлению прямо сейчас.
    // Считаем от нужды, обиды и характера — не от «уровня преступности в мире».
    function crimePropensity(p) {
        if (!p || !p.tr || p.hp <= 0) return 0;
        if (p.legalStatus === 'В тюрьме') return 0;
        if (!isAdult(p)) return 0;
        const T = p.tr, e = p.emo || {};
        let s = 0;
        s += (1 - (T.honesty ?? 0.5)) * 0.55;             // нечестность — топливо
        s += ((T.selfishness ?? 0.5) - 0.35) * 0.2;
        s += ((T.risk ?? 0.5) - 0.4) * 0.18;
        s += ((e.anger || 0) / 100) * 0.35;               // злость
        s += ((e.resent || 0) / 100) * 0.3;               // обида на мир
        s += (p.hunger > 85 ? 0.35 : p.hunger > 60 ? 0.15 : 0);   // голод толкает
        s += (p.wealth < 2 ? 0.2 : p.wealth > 24 ? -0.25 : 0);    // нужда или, наоборот, сытость
        s -= ((p.rep || 0) * 0.03);
        s -= (sim.crimeIndex || 0) * 0.002;               // в спокойном мире меньше соблазна
        if (p.inSyndicate) s += 0.25;
        if (sim.war && sim.war.active) s += 0.1;
        return Math.max(0, Math.min(1.2, s));
    }

    // Кого человек может выбрать жертвой: рядом, не родня, не сильнее себя.
    function crimeFindTarget(p, kind) {
        const K = CRIME_KINDS[kind];
        let best = null, bs = -1e9;
        for (const q of sim.people) {
            if (q === p || q.hp <= 0) continue;
            if (isRelative(p, q)) continue;
            if (q.legalStatus === 'В тюрьме') continue;
            if (K.adultsOnly && !isAdult(q)) continue;            // насилие и разбой — только взрослые
            if (kind === 'burglary') { /* дом жертвы, не она сама — проверка ниже */ }
            const d = Math.hypot(q.x - p.x, q.y - p.y);
            if (d > (kind === 'burglary' ? 900 : 460)) continue;
            // жертва не должна быть заметно сильнее: нападают на слабых
            const strong = (q.rep || 0) * 0.4 + ((q.tr && q.tr.courage) || 0.5) * 6 - (q.hp < 50 ? 3 : 0);
            const mine = (p.rep || 0) * 0.4 + ((p.tr && p.tr.courage) || 0.5) * 6;
            let sc = (mine - strong) * 0.8;
            sc -= d * 0.01;
            // обида на конкретного человека — сильный мотив
            const r = p.rel && p.rel[q.id];
            if (r && r.a < -20) sc += 2.5;
            // деньги/добро у жертвы: воры идут к тем, у кого есть что взять
            if (kind === 'theft' || kind === 'mugging' || kind === 'burglary') sc += Math.min(4, (q.wealth || 0) * 0.12);
            // насилие — не «логичный выбор»: чем меньше поводов, тем реже
            if (kind === 'rape') sc -= 1.2 + ((p.emo && p.emo.resent > 50) ? 0 : 2.0);
            if (kind === 'murder') sc -= 1.0 + (r && r.a < -35 ? 0 : 3.0);
            if (sc > bs) { bs = sc; best = q; }
        }
        return best;
    }

    // Повод для убийства: вражда, война, синдикат или крайняя обида.
    // Просто так, «из воздуха», убийств не бывает.
    function crimeMotiveFor(p, kind) {
        if (!p || !p.emo) return false;
        const e = p.emo;
        if (kind === 'murder') {
            const hasEnemy = Object.entries(p.rel || {}).some(([, r]) => r.a < -45 && r.en);
            return hasEnemy || e.resent > 55 || (e.anger > 78 && (p.tr.honesty ?? 0.5) < 0.25) || (p.inSyndicate && Math.random() < 0.4);
        }
        if (kind === 'rape') {
            return e.resent > 45 || e.anger > 70 || (1 - (p.tr.empathy ?? 0.5)) > 0.75;
        }
        if (kind === 'assault' || kind === 'mugging') return e.anger > 45 || e.resent > 30 || p.hunger > 80;
        return true;                                        // кража и взлом — по нужде и складу
    }

    // Выбор преступления: вес вида × склонность × повод × наличие оружия.
    function crimePickKind(p) {
        const prop = crimePropensity(p);
        if (prop < 0.22) return null;
        const armed = (p.weaponTier || 1) >= 2 || p.tool > 0;
        const cands = [];
        let tot = 0;
        for (const k of CRIME_ORDER) {
            const K = CRIME_KINDS[k];
            if (!crimeMotiveFor(p, k)) continue;
            let w = K.weight * (0.4 + prop);
            if (K.needWeapon && !armed) w *= 0.12;          // без оружия — почти не идут
            if (K.needWeapon && armed) w *= 1.4;
            if (p.inSyndicate) w *= 1.5;
            if (w <= 0) continue;
            cands.push([k, w]); tot += w;
        }
        if (!tot) return null;
        let r = Math.random() * tot;
        for (const [k, w] of cands) { r -= w; if (r <= 0) return k; }
        return cands[0][0];
    }

    function crimeNearbyWitnesses(p, x, y, r) {
        return sim.people.filter((q) => q !== p && q.hp > 0 && Math.hypot(q.x - x, q.y - y) <= (r || 170));
    }

    function crimeLog(entry) {
        crimeInit();
        entry.year = sim.year;
        entry.tick = sim.tickCount;
        sim.crimeLog.unshift(entry);
        if (sim.crimeLog.length > 60) sim.crimeLog.pop();
    }

    // --- шаги преступления -------------------------------------------------
    // Начинаем: выбираем вид, жертву и идём к ней. Всё остальное — в сцене.
    function crimeBegin(p) {
        crimeInit();
        if (!p || p.crime || p.hp <= 0 || p.legalStatus === 'В тюрьме') return false;
        if ((p.crimeCool || 0) > sim.tickCount) return false;
        if (sim.crimeIndex > 42 && Math.random() < 0.85) return false;    // в спокойном мире страшно
        const kind = crimePickKind(p);
        if (!kind) return false;
        const K = CRIME_KINDS[kind];
        const target = crimeFindTarget(p, kind);
        if (!target) return false;
        if (kind === 'burglary' && (target.homeIdx ?? -1) < 0) return false;
        p.crime = { kind, stage: 'approach', targetId: target.id, t: 0, started: sim.tickCount, witnessIds: [] };
        p.wanted = Math.min(10, (p.wanted || 0) + K.w * 0.2);
        const dest = kind === 'burglary' ? lifeHomePos(target) : { x: target.x, y: target.y };
        lifeGo(p, p.life || lifeInit(p), 'crime', dest, 240);
        crimeLog({ kind, actor: p.id, actorName: p.name, target: target.id, targetName: target.name,
            stage: 'замысел', place: null, result: 'готовится' });
        return true;
    }

    // Сцена: то, ради чего всё затевалось. Возвращает исход.
    function crimeScene(p) {
        const C = p.crime;
        if (!C) return;
        const P = sim.people.find((q) => q.id === C.targetId);
        const K = crimeKind(C.kind);
        if (!P || P.hp <= 0) { crimeAbort(p, 'жертва ушла'); return; }
        if (C.kind === 'vendetta') { crimeVendettaScene(p, P); return; }
        const armed = (p.weaponTier || 1) >= 2 || p.tool > 0;
        const d = Math.hypot(P.x - p.x, P.y - p.y);
        // замах не получился: жертва далеко или убежала
        if (C.kind !== 'burglary' && d > K.needClose + 30) { crimeAbort(p, 'не догнал(а)'); return; }
        const witnesses = crimeNearbyWitnesses(p, P.x, P.y, 180);
        C.witnessIds = witnesses.map((q) => q.id);
        const hitChance = Math.min(0.95, 0.35 + ((p.tr && p.tr.courage) || 0.5) * 0.3 + (armed ? 0.25 : 0));
        let result = '';
        switch (C.kind) {
            case 'theft': {
                const amt = Math.min(8, Math.max(1, (P.wealth || 0) * 0.35));
                P.wealth = Number(Math.max(0, (P.wealth || 0) - amt).toFixed(1));
                p.wealth = Number(((p.wealth || 0) + amt).toFixed(1));
                result = `украл(а) ${amt.toFixed(1)}`;
                break;
            }
            case 'burglary': {
                const amt = Math.min(14, Math.max(2, (P.wealth || 0) * 0.55 + 2));
                P.wealth = Number(Math.max(0, (P.wealth || 0) - amt).toFixed(1));
                p.wealth = Number(((p.wealth || 0) + amt).toFixed(1));
                // в доме был запас еды — его тоже унесли
                if ((P.homeIdx ?? -1) >= 0 && sim.resources.food > 4) {
                    const f = Math.min(6, sim.resources.food * 0.05);
                    sim.resources.food -= f; p.carry = Math.min(CARRY_MAX, (p.carry || 0) + Math.round(f * 0.4));
                }
                result = `взломал(а) дом, взял(а) ${amt.toFixed(1)}`;
                break;
            }
            case 'mugging': {
                const amt = Math.min(12, Math.max(2, (P.wealth || 0) * 0.6));
                P.wealth = Number(Math.max(0, (P.wealth || 0) - amt).toFixed(1));
                p.wealth = Number(((p.wealth || 0) + amt).toFixed(1));
                P.hp = Math.max(1, P.hp - 8);
                result = `отнял(а) ${amt.toFixed(1)} и ударил(а)`;
                break;
            }
            case 'assault': {
                P.hp = Math.max(1, P.hp - (10 + Math.round(Math.random() * 14)));
                result = `избил(а) до ${Math.round(P.hp)} hp`;
                break;
            }
            case 'rape': {
                // последствия: глубокий след у жертвы, страх и недоверие
                P.hp = Math.max(1, P.hp - 6);
                result = 'насилие';
                break;
            }
            case 'murder': {
                // убийство удаётся не всегда: жертва может отбиться
                if (Math.random() < hitChance) {
                    P.hp = 0;
                    result = 'убил(а)';
                } else {
                    P.hp = Math.max(1, P.hp - 25);
                    result = 'покушение сорвалось';
                }
                break;
            }
        }
        // память жертвы и свидетелей — то, что делает преступление «настоящим»
        crimeMemory(p, P, C.kind, result, witnesses);
        crimeLog({ kind: C.kind, actor: p.id, actorName: p.name, target: P.id, targetName: P.name,
            stage: 'сцена', place: { x: Math.round(P.x), y: Math.round(P.y) }, result,
            witnesses: witnesses.length });
        sim.crimeStats[C.kind] = (sim.crimeStats[C.kind] || 0) + 1;
        p.wanted = Math.min(10, (p.wanted || 0) + K.w * 0.8);
        // пик розыска: арест обнуляет wanted, но «насколько его искали» — факт
        p.crimeWantedPeak = Math.max(p.crimeWantedPeak || 0, p.wanted);
        sim.crimeIndex = Math.min(100, (sim.crimeIndex || 0) + K.w * 0.9);
        // точка на карте: место преступления видно в 3D
        crimeInit();
        sim.crimeEffects.push({ x: P.x, y: P.y, kind: C.kind, t: sim.tickCount, life: 1 });
        if (sim.crimeEffects.length > 24) sim.crimeEffects.shift();
        // личное дело преступника: в карточке видно последнее дело
        if (!Array.isArray(p.crimeHistory)) p.crimeHistory = [];
        p.lastCrimeKind = C.kind;
        p.crimeHistory.push({ kind: C.kind, target: P.name, tick: sim.tickCount, result });
        if (p.crimeHistory.length > 6) p.crimeHistory.shift();
        C.stage = witnesses.length && Math.random() < 0.75 ? 'flee' : 'done';
        C.done = sim.tickCount;
        const str = `${crimeKind(C.kind).ic} ${p.name} — ${crimeKind(C.kind).name}: ${P.name} (${result})${witnesses.length ? `, видели ${witnesses.length}` : ' без свидетелей'}.`;
        addChronicle(str);
        if (C.kind === 'murder' && P.hp <= 0) {
            addChronicle(`🗡️ ${P.name} убит(а). Община ищет ${p.name}.`);
        }
        // След для родни: у погибшего не останется памяти, поэтому виновника
        // записываем прямо в тело — с этого растёт кровная месть.
        if (P.hp <= 0) {
            P.killedBy = p.id;
            crimeRememberDead(P, p);
        }
        P.lastCrimeBy = p.id;
        if (witnesses.length && Math.random() < 0.8) crimeReport(p, witnesses);
        if (C.stage === 'flee') { p.crimeCool = sim.tickCount + DAY_TICKS * 2; lifeFlee(p, p.life || lifeInit(p)); }
        p.crime = null;
    }

    function crimeAbort(p, why) {
        if (!p) return;
        if (p.crime) {
            crimeLog({ kind: p.crime.kind, actor: p.id, actorName: p.name, target: p.crime.targetId,
                targetName: (sim.people.find((q) => q.id === p.crime.targetId) || {}).name || '—',
                stage: 'сорвалось', result: why || '' });
        }
        p.crime = null;
        p.crimeCool = sim.tickCount + DAY_TICKS * 0.5;
        if (p.life) p.life.act = 'idle';
    }

    // Память: жертва запоминает насильника навсегда (в longTermMemory),
    // свидетели — тоже. Из этого потом растут месть, суд и распри.
    function crimeMemory(p, P, kind, result, witnesses) {
        const K = CRIME_KINDS[kind];
        const heavy = kind === 'rape' || kind === 'murder' || kind === 'assault';
        const imp = heavy ? 10 : 7;
        if (P) {
            const r = relGet(P, p.id, true);
            r.a = Math.max(-100, r.a - (kind === 'murder' ? 100 : kind === 'rape' ? 80 : 45));
            r.t = 0; r.en = 1;
            // Жертва помечена: пока она «пострадавшая», над головой горит метка,
            // а в карточке видно, от кого. Без этого значок жертвы не появлялся.
            P.crimeVictimUntil = sim.tickCount + DAY_TICKS * (heavy ? 4 : 2);
            P.crimeVictimBy = p.id;
            recordPersonCausalEvent(P, kind === 'murder' ? 6 : 13, `${p.name}: ${K.name}`, p.name, imp);
            psyLog(P, `Пережил(а) ${K.name} — ${p.name}`);
            if (kind === 'rape' || kind === 'murder') {
                // глубокий след: место, виновник, страх
                if (!Array.isArray(P.longTermMemory)) P.longTermMemory = [];
                P.longTermMemory.unshift({ text: `${K.name}: ${p.name}`, place: { x: P.x, y: P.y }, deep: true,
                    tick: sim.tickCount, danger: 'person', who: p.id });
                if (P.longTermMemory.length > 24) P.longTermMemory.pop();
                psyImpulse(P, 'fear', 55); psyImpulse(P, 'safe', -40); psyImpulse(P, 'anx', 40);
                if (!Array.isArray(P.avoid)) P.avoid = [];
                P.avoid.push({ x: p.x, y: p.y, u: sim.tickCount + DAY_TICKS * 8 });
                if (P.avoid.length > 4) P.avoid.shift();
                P.memTrauma = Math.min(100, (P.memTrauma || 0) + 25);
            } else {
                psyImpulse(P, 'anger', 30); psyImpulse(P, 'resent', 25); psyImpulse(P, 'safe', -20);
            }
        }
        for (const w of witnesses || []) {
            if (!w || w === P) continue;
            recordPersonCausalEvent(w, 18, `Видел(а) ${K.name}: ${p.name}`, p.name, heavy ? 9 : 7.5);
            psyLog(w, `Свидетель ${K.name}: ${p.name} над ${P ? P.name : 'человеком'}`);
            psyImpulse(w, 'fear', heavy ? 30 : 12);
            const rw = relGet(w, p.id, true); rw.a = Math.max(-100, rw.a - 30); rw.t = Math.max(0, rw.t - 20);
        }
    }

    // Свидетели идут к страже (или, если стражи нет, кричат на весь посёлок).
    function crimeReport(p, witnesses) {
        const guards = sim.people.filter((q) => (q.role || '').includes('Страж') && q.hp > 0 && q.legalStatus !== 'В тюрьме');
        if (!guards.length) {
            addChronicle('📣 О преступлении узнал весь посёлок — стражи нет, судить некому.');
            return;
        }
        crimeInit();
        const g = guards[Math.floor(Math.random() * guards.length)];
        g.crimeLead = { suspectId: p.id, until: sim.tickCount + DAY_TICKS * 1.6, kind: p.crime ? p.crime.kind : 'theft' };
        g.wanted = Math.min(10, (g.wanted || 0) + 0);   // не нужно, оставляем 0 — это жертва, не страж
        addChronicle(`🛡️ ${g.name} получил(а) донесение и идёт по следу ${p.name}.`);
    }

    // Стражник у погони: подошёл и взял. Насилие над ним не считается.
    function crimeArrest(guard, p) {
        if (!guard || !p || p.hp <= 0) return;
        p.legalStatus = 'В тюрьме';
        p.prisonTicks = DAY_TICKS * 2;
        p.courtTried = false;                       // приговор ещё не вынесен
        p.wanted = 0;
        p.crimeCool = sim.tickCount + DAY_TICKS * 6;
        if (p.crime) p.crime = null;
        if (p.life) p.life.act = 'idle';
        if (!sim.prison) sim.prison = { n: 0 };
        sim.prison.n = (sim.prison.n || 0) + 1;
        // Пойманного ждёт не приговор по шаблону, а суд: срок считает crimeCourt
        // на следующем шаге мира. Здесь только «под стражей».
        p.prisonTicks = DAY_TICKS * 2;
        const home = lifeBuilding('prison');
        p.x = home.x + 18; p.y = home.y + 22;
        recordPersonCausalEvent(p, 20, `${guard.name} арестовал(а) меня`, guard.name, 9.2);
        recordPersonCausalEvent(guard, 17, `Задержал(а) ${p.name}`, p.name, 8.4);
        psyImpulse(p, 'fear', 30); psyImpulse(p, 'shame', 20);
        addChronicle(`🚔 ${guard.name} задержал(а) ${p.name}. Суд ждёт.`);
        crimeLog({ kind: 'arrest', actor: p.id, actorName: p.name, target: guard.id, targetName: guard.name,
            stage: 'задержание', result: 'в тюрьме', place: { x: Math.round(p.x), y: Math.round(p.y) } });
        playSoftSound('alert');
    }

    // Убитый остаётся в коротком списке (id, имя, родня): по нему родня
    // узнаёт о смерти и решает мстить.
    function crimeRememberDead(P, killer) {
        crimeInit();
        sim.crimeDead.unshift({ id: P.id, name: P.name, by: killer ? killer.id : null,
            byName: killer ? killer.name : '—', parents: (P.parents || []).slice(),
            kinIds: sim.people.filter((q) => isRelative(q, P)).map((q) => q.id), tick: sim.tickCount });
        if (sim.crimeDead.length > 12) sim.crimeDead.pop();
        return sim.crimeDead[0];
    }

    // ---- Сцена кровной мести -------------------------------------------
    // Мститель и убийца стоят рядом. Исход решает не «бросок кубика», а то,
    // кто из них сильнее сейчас: мститель часто проигрывает и сам получает
    // рану, а убийца может погибнуть. В любом случае это запомнят все.
    function crimeVendettaScene(p, P) {
        const C = p.crime;
        if (!C) return;
        if (Math.hypot(P.x - p.x, P.y - p.y) > 40) { crimeAbort(p, 'убийца ушёл'); return; }
        // Убийца может спать: месть его разбудит. Иначе мститель стоял у дома
        // всю ночь, а сцена не начиналась (найдено замером траектории).
        if (P.life && (P.life.act === 'sleep' || P.life.walk)) {
            P.life.act = 'idle'; P.life.walk = false; P.life.t = 0;
            psyImpulse(P, 'fear', 40); psyImpulse(P, 'anger', 20);
        }
        const witnesses = crimeNearbyWitnesses(p, P.x, P.y, 180);
        const pPow = (p.hp || 0) * 0.5 + ((p.tr && p.tr.courage) || 0.5) * 50 + (p.tool > 0 ? 25 : 0);
        const qPow = (P.hp || 0) * 0.55 + ((P.tr && P.tr.courage) || 0.5) * 50 + (P.tool > 0 ? 30 : 0) + 20;
        const win = pPow + Math.random() * 45 > qPow;
        let result;
        if (win) {
            P.hp = 0;
            result = 'отомстил(а)';
        } else {
            p.hp = Math.max(1, (p.hp || 50) - (25 + Math.round(Math.random() * 25)));
            P.hp = Math.max(1, (P.hp || 50) - 20);
            result = 'месть не удалась, сам(а) ранен(а)';
        }
        p.kinVendetta = [];                    // счёт закрыт, клятва снята
        crimeLog({ kind: 'vendetta', actor: p.id, actorName: p.name, target: P.id, targetName: P.name,
            stage: 'сцена', place: { x: Math.round(P.x), y: Math.round(P.y) }, result,
            witnesses: witnesses.length });
        sim.crimeEffects.push({ x: P.x, y: P.y, kind: 'vendetta', t: sim.tickCount, life: 1 });
        if (sim.crimeEffects.length > 24) sim.crimeEffects.shift();
        if (P.hp <= 0) {
            P.killedBy = p.id;
            crimeRememberDead(P, p);
            addChronicle(`🩸 ${p.name} отомстил(а) ${P.name}. Кровь за кровь.`);
            addChronicle(`🕯️ ${P.name} убит(а) в кровной мести. Посёлок затих.`);
        } else {
            addChronicle(`🩸 ${p.name} напал(а) на ${P.name} из кровной мести — не вышло, оба ранены.`);
        }
        for (const w of witnesses) {
            if (!w || w === P || w === p) continue;
            recordPersonCausalEvent(w, 18, `Видел(а) кровную месть: ${p.name} → ${P.name}`, p.name, 9.4);
            psyImpulse(w, 'fear', 35);
            const rw = relGet(w, p.id, true); rw.a = Math.max(-100, rw.a - 25);
        }
        // после мести человек сам в розыске: его теперь тоже будут искать
        p.wanted = Math.min(10, (p.wanted || 0) + 4);
        p.crime = null;
        p.crimeCool = sim.tickCount + DAY_TICKS * 3;
        if (p.life) p.life.act = 'idle';
        const g = sim.people.find((q) => (q.role || '').includes('Страж') && q.hp > 0);
        if (g) g.crimeLead = { suspectId: p.id, until: sim.tickCount + DAY_TICKS * 1.5, kind: 'murder' };
    }

    // ---- Суд: срок решает сход, а не константа -------------------------
    // Раньше все получали ровно 2 дня независимо от тяжести. Теперь суд
    // смотрит на само дело и на то, как человека знают: убийство — до 12 дней,
    // кража — до 3; уважаемого человека с хорошей репутацией судят мягче,
    // а при повторном деле — строже. На суде могут вступиться родные жертвы.
    // ---- Настоящий сход над пойманным -----------------------------------
    // Раньше приговор «приходил» в тюрьму: человек сидел, число менялось.
    // Теперь сначала дело открывается на площади: обвинитель, защитник,
    // слушатели. Каждый идёт туда ногами, и только когда все собрались —
    // сход выносит срок. Это видно в 3D и остаётся в летописи.
    function crimeOpenCourt(x, judge) {
        crimeInit();
        const hall = lifeBuilding('hall');
        const caseId = 'case-' + x.id;
        if (sim.courtCases.some((c) => c.id === caseId)) return null;
        const K = crimeKind(x.lastCrimeKind || 'theft');
        // обвинитель: стража, а если её нет — самый уважаемый взрослый
        const accuser = judge || sim.people.find((q) => (q.role || '').includes('Страж') && q.hp > 0 && q !== x) ||
            sim.people.find((q) => q.hp > 0 && isAdult(q) && q !== x) || null;
        // защитник: родня подсудимого или тот, кто его хорошо знает
        const defender = sim.people.find((q) => q !== x && q !== accuser && q.hp > 0 && isAdult(q) &&
            isRelative(q, x) && (q.rep || 50) > 40) ||
            sim.people.find((q) => q !== x && q !== accuser && q.hp > 0 && isAdult(q) &&
                (relGet(q, x.id, true).a || 0) > 25) || null;
        // зовём в первую очередь тех, кто уже рядом с площадью: сход — это
        // те, кто пришёл, а не весь посёлок через полкарты
        const near = (q) => Math.hypot(q.x - hall.x, q.y - hall.y);
        const listeners = sim.people.filter((q) => q !== x && q !== accuser && q !== defender && q.hp > 0 &&
            isAdult(q)).sort((u, v) => near(u) - near(v)).slice(0, 7);
        x.x = hall.x - 24; x.y = hall.y + 24;
        const C = { id: caseId, x: x.id, xName: x.name, kind: x.lastCrimeKind || 'theft',
            accuserId: accuser ? accuser.id : null, defenderId: defender ? defender.id : null,
            listenerIds: listeners.map((q) => q.id), started: sim.tickCount,
            hall: { x: hall.x, y: hall.y }, stage: 'gather', days: 0 };
        sim.courtCases.push(C);
        // все идут к ратуше: подсудимый — в центр, остальные — кругом
        const ring = (i, n) => {
            const a = (i / Math.max(1, n)) * Math.PI * 2;
            return { x: hall.x + Math.cos(a) * 46, y: hall.y + 30 + Math.sin(a) * 30 };
        };
        if (accuser && accuser.life) { accuser.life.act = 'idle'; lifeGo(accuser, accuser.life, 'council', ring(0, 3 + listeners.length), 420); }
        if (defender && defender.life) { defender.life.act = 'idle'; lifeGo(defender, defender.life, 'council', ring(1, 3 + listeners.length), 420); }
        listeners.forEach((q, i) => { q.life = q.life || lifeInit(q); q.life.act = 'idle'; lifeGo(q, q.life, 'council', ring(2 + i, 3 + listeners.length), 420); });
        if (x.life) { x.life.act = 'idle'; lifeGo(x, x.life, 'council', { x: hall.x, y: hall.y + 26 }, 500); }
        recordPersonCausalEvent(x, 20, 'Судят на сходе', accuser ? accuser.name : 'Сход', 9.1);
        addChronicle(`⚖️ На площади судят ${x.name} за ${K.name}${accuser ? ` — обвиняет ${accuser.name}` : ''}${defender ? `, защищает ${defender.name}` : ''}.`);
        crimeLog({ kind: 'court', actor: x.id, actorName: x.name, target: accuser ? accuser.id : null,
            targetName: accuser ? accuser.name : 'Сход', stage: 'сход начался', result: 'собрались',
            place: { x: Math.round(hall.x), y: Math.round(hall.y) } });
        return C;
    }

    // Заключённый не «живёт» на воле между шагами мира. Раньше он продолжал
    // ходить по делам, пока срок тикает, и в карточке было одно, а на площади
    // другое. Теперь его место — тюрьма, и это видно и в 3D, и в тесте.
    function crimeHoldTick() {
        for (const p of sim.people) {
            if (p.legalStatus !== 'В тюрьме' || p.hp <= 0) continue;
            const pr = lifeBuilding('prison');
            const d = Math.hypot(p.x - pr.x, p.y - pr.y);
            if (d > 90) { p.x = pr.x + 30; p.y = pr.y + 40; }
            const L = p.life || lifeInit(p);
            L.walk = false; L.t = 0; L.act = 'idle';
            if (p.crime) p.crime = null;              // в тюрьме дела не идут
            if (p.crimeLead) p.crimeLead = null;
        }
    }

    function crimeCourtTick() {
        if (!Array.isArray(sim.courtCases) || !sim.courtCases.length) return;
        const keep = [];
        for (const C of sim.courtCases) {
            const x = sim.people.find((q) => q.id === C.x);
            if (!x || x.legalStatus !== 'В тюрьме' || x.hp <= 0) continue;   // дело распалось
            const acc = C.accuserId ? sim.people.find((q) => q.id === C.accuserId) : null;
            const def = C.defenderId ? sim.people.find((q) => q.id === C.defenderId) : null;
            const lis = C.listenerIds.map((id) => sim.people.find((q) => q.id === id)).filter(Boolean);
            const hall = C.hall;
            const near = (q) => q && Math.hypot(q.x - hall.x, q.y - hall.y) < 90;
            if (C.stage === 'gather') {
                // отставших подталкиваем: их действие могло смениться по нужде
                for (const q of [acc, def, ...lis]) {
                    if (!q || near(q)) continue;
                    const Lq = q.life || lifeInit(q);
                    if (Lq.act !== 'council') { Lq.act = 'idle'; lifeGo(q, Lq, 'council', { x: hall.x + 20, y: hall.y + 30 }, 420); }
                }
                const ready = near(x) && (!acc || near(acc)) && (!def || near(def)) &&
                    lis.filter(near).length >= Math.min(2, lis.length);
                if (ready) {
                    C.stage = 'speak'; C.spokeAt = sim.tickCount;
                    addChronicle(`🗣️ Сход собрался: ${x.name} слушает обвинение.`);
                } else if (sim.tickCount - C.started > 2700) {
                    // не собрались — судим заочно, но это видно в летописи
                    C.stage = 'speak'; C.spokeAt = sim.tickCount; C.byDefault = true;
                    addChronicle(`⚖️ Сход не собрался полностью — ${x.name} судят заочно.`);
                }
                keep.push(C); continue;
            }
            if (C.stage === 'speak') {
                if (sim.tickCount - (C.spokeAt || 0) < 40) { keep.push(C); continue; }
                // высказывания: каждый, кто пришёл, сдвигает срок
                let soft = 0, hard = 0;
                for (const q of lis) {
                    const rel = (relGet(q, x.id, true).a || 0);
                    if (rel > 10 || (isRelative(q, x) && q.rep > 50)) soft++; else if (rel < -10) hard++;
                }
                C.soft = soft; C.hard = hard;
                const days = crimeSentenceDays(x, soft, hard);
                C.days = days;
                C.stage = 'verdict';
                crimeApplySentence(x, days, acc || def, C);
                addChronicle(`⚖️ Сход вынес приговор ${x.name}: ${days} дн.` +
                    (soft || hard ? ` (за ${soft}, против ${hard})` : ''));
                keep.push(C); continue;
            }
            if (C.stage === 'verdict') {
                if (sim.tickCount - (C.verdictAt || 0) < 20) { keep.push(C); continue; }
                C.stage = 'done';
                if (sim.tickCount - (C.verdictAt || 0) > 200) continue;   // дело закрыто
                keep.push(C); continue;
            }
            if (C.stage !== 'done') keep.push(C);
        }
        sim.courtCases = keep;
        sim.crimeStats.courts = (sim.crimeStats.courts || 0) + 0;
    }

    // ---- Побег из тюрьмы ------------------------------------------------
    // Сидящий не просто ждёт срок: раз в сутки он решает, бежать ли. Шанс
    // зависит от характера (риск, смелость) и от того, насколько строг срок.
    // Побег не отменяет розыск: стража узнаёт и идёт по следу, а срок растёт.
    function crimeEscapeChance(p) {
        const tr = p.tr || {};
        const risk = tr.risk !== undefined ? tr.risk : 0.5;
        const courage = tr.courage !== undefined ? tr.courage : 0.5;
        const days = Math.max(1, (p.prisonTicks || 0) / DAY_TICKS);
        let k = 0.10 + risk * 0.18 + courage * 0.12;
        k += Math.min(0.18, days * 0.02);            // долгий срок толкает на побег
        if (p.rep && p.rep > 70) k *= 0.6;            // уважаемый рискует меньше
        if (p.energy < 25) k *= 0.5;
        return Math.max(0.02, Math.min(0.55, k));
    }

    function crimeEscapeTick() {
        crimeInit();
        for (const p of sim.people) {
            if (p.legalStatus !== 'В тюрьме' || !p.courtTried) continue;
            if (sim._noEscapeUntil && sim.tickCount < sim._noEscapeUntil) continue;
            if (sim.tickCount - (p.lastEscapeTry || -1e9) < DAY_TICKS) continue;
            p.lastEscapeTry = sim.tickCount;
            if (Math.random() > crimeEscapeChance(p)) continue;
            const prison = lifeBuilding('prison');
            // побег удаётся, если рядом нет стражи; иначе его возвращают
            const guard = sim.people.find((q) => (q.role || '').includes('Страж') &&
                q.hp > 0 && q.legalStatus !== 'В тюрьме' && Math.hypot(q.x - prison.x, q.y - prison.y) < 90);
            if (guard) {
                p.prisonTicks = Math.round((p.prisonTicks || 0) * 1.5);
                recordPersonCausalEvent(p, 20, `${guard.name} поймал(а) на побеге`, guard.name, 9.0);
                psyImpulse(p, 'fear', 20); psyImpulse(p, 'shame', 20);
                addChronicle(`🔒 ${p.name} пытался(ась) бежать — ${guard.name} вернул(а) обратно. Срок увеличен.`);
                crimeLog({ kind: 'escape', actor: p.id, actorName: p.name, target: guard.id, targetName: guard.name,
                    stage: 'побег сорвался', result: 'срок ×1.5', place: { x: Math.round(p.x), y: Math.round(p.y) } });
                continue;
            }
            // удалось: он вне тюрьмы, но в розыске
            p.legalStatus = 'Законопослушный';
            p.prisonTicks = 0;
            p.courtTried = false;
            p.escapedFrom = { kind: p.lastCrimeKind || 'theft', at: sim.tickCount };
            p.wanted = Math.min(10, Math.max(p.wanted || 0, 5.5));
            p.crimeCool = sim.tickCount + DAY_TICKS * 2;
            p.x = prison.x + (Math.random() < 0.5 ? -70 : 70);
            p.y = prison.y + 40 + Math.random() * 40;
            sim.crimeStats.escape = (sim.crimeStats.escape || 0) + 1;
            recordPersonCausalEvent(p, 23, 'Бежал(а) из-под стражи', 'Стража', 9.4);
            psyImpulse(p, 'hope', 25); psyImpulse(p, 'fear', 30);
            addChronicle(`🏃 ${p.name} бежал(а) из-под стражи. Стража ищет.`);
            crimeLog({ kind: 'escape', actor: p.id, actorName: p.name, target: null, targetName: 'Стража',
                stage: 'побег', result: 'на свободе, в розыске', place: { x: Math.round(p.x), y: Math.round(p.y) } });
            // Стража должна получить след ВСЕГДА. Раньше искали любого стражника
            // с hp>0 — если он сам сидел в тюрьме, след пропадал.
            let g = sim.people.find((q) => (q.role || '').includes('Страж') && q.hp > 0 && q.legalStatus !== 'В тюрьме');
            if (!g) g = sim.people.find((q) => (q.role || '').includes('Страж') && q.hp > 0);
            if (!g) {
                const adult = sim.people.find((q) => q.hp > 0 && isAdult(q) && q.legalStatus !== 'В тюрьме');
                if (adult) { adult.role = 'Страж/судья'; g = adult; }
            }
            if (g) g.crimeLead = { suspectId: p.id, until: sim.tickCount + DAY_TICKS * 1.6, kind: 'escape' };
        }
    }

    // ---- Помилование ----------------------------------------------------
    // Сход может простить: за прежние заслуги и по просьбе родни. Это не
    // «отмена наказания по умолчанию»: помилование — событие с именами,
    // и оно остаётся в памяти и у помилованного, и у того, кто просил.
    function crimePardonTick() {
        crimeInit();
        for (const x of sim.people) {
            if (x.legalStatus !== 'В тюрьме' || !x.courtTried) continue;
            if (sim.tickCount - (x.lastPardonTry || -1e9) < DAY_TICKS * 1.2) continue;
            x.lastPardonTry = sim.tickCount;
            const rep = x.rep || 50;
            const kin = sim.people.find((q) => q !== x && q.hp > 0 && isRelative(q, x) && (q.rep || 50) > 55);
            let chance = rep > 78 ? 0.22 : rep > 62 ? 0.12 : rep < 25 ? 0.02 : 0.05;
            if (kin) chance += 0.10;
            if ((x.lastCrimeKind === 'murder' || x.lastCrimeKind === 'rape')) chance *= 0.3;
            if (Math.random() > chance) continue;
            const who = kin || sim.people.find((q) => (q.role || '').includes('Страж') && q.hp > 0) || null;
            x.legalStatus = 'Законопослушный';
            x.prisonTicks = 0;
            x.courtTried = false;
            x.pardoned = (x.pardoned || 0) + 1;
            const prison = lifeBuilding('prison');
            x.x = prison.x + 34; x.y = prison.y + 44;
            recordPersonCausalEvent(x, 23, `Помилован(а) сходом${who ? ' по просьбе ' + who.name : ''}`, who ? who.name : 'Сход', 9.1);
            psyImpulse(x, 'hope', 30); psyImpulse(x, 'shame', 15);
            if (who && who !== x) {
                recordPersonCausalEvent(who, 17, `Просил(а) за ${x.name}`, x.name, 7.8);
                const r = relGet(x, who.id, true); r.a = Math.min(100, r.a + 30); r.en = 0;
            }
            addChronicle(`🕊️ ${x.name} помилован(а) сходом${who ? ` — за него(неё) просил(а) ${who.name}` : ''}.`);
            crimeLog({ kind: 'pardon', actor: x.id, actorName: x.name, target: who ? who.id : null,
                targetName: who ? who.name : 'Сход', stage: 'помилование', result: 'на свободе',
                place: { x: Math.round(x.x), y: Math.round(x.y) } });
            if (!sim.crimeStats.pardon) sim.crimeStats.pardon = 0;
            sim.crimeStats.pardon += 1;
        }
    }

    // Срок как функция дела + того, что сказали на сходе.
    // Вынесено отдельно: crimeCourt (заочный путь) и сход считают одинаково.
    function crimeSentenceDays(x, soft, hard) {
        const K = crimeKind(x.lastCrimeKind || 'theft');
        let days = 2 + K.w * 1.6;
        const rep = Math.max(0, Math.min(100, x.rep || 50));
        days *= rep > 70 ? 0.6 : rep > 45 ? 0.85 : rep < 20 ? 1.35 : 1;
        if ((x.crimeHistory || []).length >= 3) days *= 1.3;
        if (x.lastCrimeKind === 'murder') days += 2;
        days *= 1 - Math.min(0.35, (soft || 0) * 0.09) + Math.min(0.5, (hard || 0) * 0.12);
        return Math.max(1, Math.round(days));
    }

    // Приговор вступает в силу: срок, память, звук. Отдельно от расчёта,
    // чтобы сход мог сначала показать «обвинение», а потом уже приговор.
    function crimeApplySentence(x, days, judge, C) {
        x.prisonTicks = DAY_TICKS * days;
        x.courtDays = days;
        x.courtTried = true;
        if (C) C.verdictAt = sim.tickCount;
        if (C && C.soft + C.hard > 0) {
            x.courtVotes = { soft: C.soft, hard: C.hard };
        }
        sim.crimeStats.courts = (sim.crimeStats.courts || 0) + 1;
        const K = crimeKind(x.lastCrimeKind || 'theft');
        recordPersonCausalEvent(x, 20, `Сход: ${days} дн. за ${K.name}`, judge ? judge.name : 'Сход', 9.3);
        psyImpulse(x, K.w >= 3 ? 'fear' : 'shame', K.w >= 3 ? 25 : 15);
        crimeLog({ kind: 'court', actor: x.id, actorName: x.name, target: judge ? judge.id : null,
            targetName: judge ? judge.name : 'Сход', stage: 'суд', result: `${days} дн.`,
            place: { x: Math.round(x.x), y: Math.round(x.y) } });
        return days;
    }

    function crimeCourt(judge, x) {
        if (!x || x.legalStatus !== 'В тюрьме') return null;
        const K = CRIME_KINDS[x.lastCrimeKind] || CRIME_KINDS.theft;
        let days = 2 + K.w * 1.6;
        const rep = Math.max(0, Math.min(100, x.rep || 50));
        days *= rep > 70 ? 0.6 : rep > 45 ? 0.85 : rep < 20 ? 1.35 : 1;
        const prev = (x.crimeHistory || []).length;
        if (prev >= 3) days *= 1.3;
        // тюрьма + 1 день за убийство: это не «просто преступление»
        if (x.lastCrimeKind === 'murder') days += 2;
        days = Math.max(1, Math.round(days));
        x.prisonTicks = DAY_TICKS * days;
        x.courtDays = days;
        recordPersonCausalEvent(x, 20, `Суд: ${days} дн. за ${K.name}`, judge ? judge.name : 'Сход', 9.3);
        psyImpulse(x, K.w >= 3 ? 'fear' : 'shame', K.w >= 3 ? 25 : 15);
        const victim = (x.crimeHistory || []).slice(-1)[0];
        addChronicle(`⚖️ Сход судил ${x.name} за ${K.name}${victim ? ` (${victim.target})` : ''}: ${days} дн. ` +
            `под стражей${rep > 70 ? ', срок смягчён за прежние заслуги' : ''}.`);
        crimeLog({ kind: 'court', actor: x.id, actorName: x.name, target: judge ? judge.id : null,
            targetName: judge ? judge.name : 'Сход', stage: 'суд', result: `${days} дн.`, place: { x: Math.round(x.x), y: Math.round(x.y) } });
        if (x.courtDays >= 4) {
            // тяжело: родня жертвы может потребовать большего
            crimeKinVengeance(x);
        }
        return { days };
    }

    // ---- Кровная месть: родня жертвы идёт за убийцей -------------------
    // Убийство не заканчивается смертью жертвы: брат, муж или сын помнит и
    // через некоторое время идёт мстить. Месть — не «убийство из корысти»,
    // а расплата: у неё своя запись в летописи и свой след в памяти.
    function crimeKinOf(victim) {
        if (!victim) return null;
        const id = victim.killedBy;
        if (!id) return null;
        return sim.people.find((q) => q.id === id && q.hp > 0) || null;
    }

    function crimeKinVengeance(killer) {
        // кто из живых — родня убитого? Убитый мог уже уйти из sim.people
        // через cullDead, поэтому смотрим ещё и в списке последних убитых.
        crimeInit();
        const dead = sim.crimeDead.find((q) => q.by === (killer && killer.id)) ||
            sim.people.find((q) => q.hp <= 0 && q.killedBy === (killer && killer.id));
        // Только живые: isRelative считает роднёй и самого убитого, и других
        // умерших — раньше выбор падал на них и клятва молча не давалась.
        const kin = dead ? sim.people.filter((q) => q.hp > 0 && q.id !== dead.id && isRelative(q, dead)) : [];
        if (!kin.length) return false;
        const r = kin[(Math.random() * kin.length) | 0];
        if (!r || r.hp <= 0) return false;
        if (!Array.isArray(r.kinVendetta)) r.kinVendetta = [];
        if (r.kinVendetta.includes(killer.id)) return false;
        r.kinVendetta.push(killer.id);
        r.kinVendettaTick = sim.tickCount;
        recordPersonCausalEvent(r, 8, `Поклялся(ась) отомстить ${killer.name} за ${dead.name}`, killer.name, 9.6);
        psyImpulse(r, 'anger', 45); psyImpulse(r, 'resent', 40);
        addChronicle(`🩸 ${r.name} поклялся(ась) отомстить ${killer.name} за ${dead.name}.`);
        return true;
    }

    // Кто-то из родни мстит: идёт к убийце и решает дело силой. Не «магия
    // из таблицы»: маршрут, сцена, исход — как у обычного дела.
    function crimeVendettaTick(p) {
        if (!p || !Array.isArray(p.kinVendetta) || !p.kinVendetta.length) return false;
        if (p.hp <= 0 || p.crime || p.legalStatus === 'В тюрьме') return false;
        const id = p.kinVendetta[0];
        const killer = sim.people.find((q) => q.id === id && q.hp > 0);
        if (!killer) { p.kinVendetta.shift(); return false; }
        if (sim.tickCount - (p.kinVendettaTick || 0) < DAY_TICKS * 1.5) return false;
        const L = p.life || lifeInit(p);
        if (L.act === 'pursue') return true;              // уже в пути
        const dest = { x: killer.x, y: killer.y };
        p.crime = { kind: 'vendetta', stage: 'approach', targetId: killer.id, t: 0, started: sim.tickCount, witnessIds: [] };
        lifeGo(p, L, 'pursue', dest, 400);
        // идём как преступление — тем же хуком, что и обычное дело
        p.crime.kind = 'vendetta';
        return true;
    }

    // Тик: бежать за преступником, если стража получила донесение.
    function crimeGuardTick(guard) {
        if (!guard || guard.legalStatus === 'В тюрьме' || guard.hp <= 0) return;
        const lead = guard.crimeLead;
        if (!lead || lead.until < sim.tickCount) { guard.crimeLead = null; return; }
        const p = sim.people.find((q) => q.id === lead.suspectId);
        if (!p || p.hp <= 0 || p.legalStatus === 'В тюрьме') { guard.crimeLead = null; return; }
        const d = Math.hypot(p.x - guard.x, p.y - guard.y);
        if (d < 34) { crimeArrest(guard, p); guard.crimeLead = null; return; }
        const L = guard.life || lifeInit(guard);
        // Погоня — не обычное дело: её нельзя «завершить», как работу. Раньше
        // стражник доходил до старой точки, lifeFinish ставил act='idle', и
        // следующее решение жизни уводило его искать пару. Теперь цель
        // обновляется КАЖДЫЙ тик (см. crimes-pursue-follow в lifeWalk), а здесь
        // только следим, чтобы действие и бег были на месте.
        if (L.act !== 'pursue' || !L.walk) {
            L.act = 'pursue'; L.x = p.x; L.y = p.y; L.dur = 1e9; L.t = 1e9;
            L.walk = Math.hypot(p.x - guard.x, p.y - guard.y) > 6;
            L.stuck = 0; L.walkT = 0;
            guard.currentGoal = 'Гонится за преступником';
            if (Math.random() < 0.3) addChronicle(`🏃 ${guard.name} гонится за ${p.name}.`);
        }
    }

    // Шаг жизни «идёт на преступление»: подход → сцена.
    function crimeLifeTick(p, L) {
        const C = p.crime;
        if (!C) return;
        if (L.act !== 'crime' && L.act !== 'pursue' && C.kind !== 'vendetta') { crimeAbort(p, 'отвлёкся'); return; }
        if (L.act !== 'crime' && L.act !== 'pursue') {
            // Жизнь решает заново каждый тик и может увести человека с замысла
            // (поиск пары, орудие). Раньше дело из-за этого молча бросалось.
            // Возвращаем к цели, а сдаёмся только если она правда ушла.
            const P0 = sim.people.find((q) => q.id === C.targetId);
            if (!P0 || P0.hp <= 0) { crimeAbort(p, 'жертва ушла'); return; }
            C.stall = (C.stall || 0) + 1;
            if (C.stall > 400) { crimeAbort(p, 'отвлёкся'); return; }
            lifeGo(p, L, 'pursue', C.kind === 'burglary' ? lifeHomePos(P0) : { x: P0.x, y: P0.y }, 400);
            return;
        }
        if (L.walk) return;                                    // ещё идёт
        C.t += 1;
        if (C.stage === 'approach') {
            const P = sim.people.find((q) => q.id === C.targetId);
            if (!P || P.hp <= 0) { crimeAbort(p, 'жертва ушла'); return; }
            // если жертва отбежала — подойти заново
            const dest = C.kind === 'burglary' ? lifeHomePos(P) : { x: P.x, y: P.y };
            // Подходить надо вплотную: раньше хватало needClose+24, и сцена
            // запускалась за 30–50 единиц — «ударил издалека». Теперь порог
            // вида плюс пара шагов, а не «где-то рядом».
            const reach = crimeKind(C.kind).needClose + 4;
            if (Math.hypot(dest.x - p.x, dest.y - p.y) > reach) {
                lifeGo(p, L, 'crime', dest, 240);
                if (C.t > 1400) crimeAbort(p, 'не догнал(а)');
                return;
            }
            C.stage = 'scene';
            L.dur = crimeKind(C.kind).dur; L.t = L.dur;
            return;
        }
        if (C.stage === 'scene') {
            if (--L.t <= 0) crimeScene(p);
        }
    }

    // Раз в ~600 тиков: мирная жизнь общины может родить преступника —
    // и это не абстракция, а конкретный человек с мотивом.
    function crimeWorldTick() {
        crimeInit();
        // тюремные сроки идут
        for (const p of sim.people) {
            if (p.legalStatus !== 'В тюрьме') continue;
            p.prisonTicks = (p.prisonTicks || 0) - 600;
            if (p.prisonTicks <= 0) {
                p.legalStatus = 'Законопослушный';
                p.prisonTicks = 0;
                p.courtTried = false;
                p.x = lifeBuilding('prison').x + 30;
                p.y = lifeBuilding('prison').y + 40;
                psyImpulse(p, 'hope', 12);
                recordPersonCausalEvent(p, 23, 'Освобождён(а) по сроку', 'Суд', 7.4);
                addChronicle(`🚪 ${p.name} вышел(ла) на свободу.`);
            }
        }
        // суд над пойманными: сначала сход на площади, приговор — после него.
        // crimeCourt остаётся запасным путём (нет места / сход не собрался).
        crimeHoldTick();
        crimeCourtTick();
        for (const x of sim.people) {
            if (x.legalStatus !== 'В тюрьме' || x.courtTried) continue;
            const judge = sim.people.find((q) => (q.role || '').includes('Страж') && q.hp > 0) ||
                sim.people.find((q) => q.hp > 0 && isAdult(q)) || null;
            const opened = crimeOpenCourt(x, judge);
            if (!opened) {
                const days = crimeSentenceDays(x, 0, 0);
                crimeApplySentence(x, days, judge, null);
                addChronicle(`⚖️ Сход не собрался — ${x.name} судят заочно: ${days} дн.`);
            }
        }
        // побег и помилование: отдельные решения, не каждый шаг мира
        crimeEscapeTick();
        crimePardonTick();
        // стражи идут по следу
        for (const g of sim.people) {
            if ((g.role || '').includes('Страж') && g.crimeLead) crimeGuardTick(g);
        }
        // кровная месть: родня сама решает, когда идти
        for (const p of sim.people) {
            if (p.hp > 0 && Array.isArray(p.kinVendetta) && p.kinVendetta.length) crimeVendettaTick(p);
        }
        // новые преступления: не чаще раза в полдня и не в голодном упадке
        if (sim.tickCount - (sim._lastCrimeTry || -1e9) < DAY_TICKS * 0.6) return;
        sim._lastCrimeTry = sim.tickCount;
        const cands = sim.people.filter((p) => p.hp > 0 && isAdult(p) && p.legalStatus !== 'В тюрьме' && !p.crime);
        if (!cands.length) return;
        // кого тянет — тот и идёт; проверяем 3 случайных, чтобы не гонять всех
        for (let i = 0; i < 3; i++) {
            const p = cands[(Math.random() * cands.length) | 0];
            if (Math.random() > 0.5) continue;
            if (crimeBegin(p)) break;
        }
    }
