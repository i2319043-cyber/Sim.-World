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

    function crimeInit() {
        if (!Array.isArray(sim.crimeLog)) sim.crimeLog = [];
        if (!sim.crimeStats) sim.crimeStats = { theft: 0, burglary: 0, mugging: 0, assault: 0, rape: 0, murder: 0 };
        if (sim.crimeEffects === undefined) sim.crimeEffects = [];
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
        const K = CRIME_KINDS[C.kind];
        if (!P || P.hp <= 0) { crimeAbort(p, 'жертва ушла'); return; }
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
        sim.crimeIndex = Math.min(100, (sim.crimeIndex || 0) + K.w * 0.9);
        // точка на карте: место преступления видно в 3D
        crimeInit();
        sim.crimeEffects.push({ x: P.x, y: P.y, kind: C.kind, t: sim.tickCount, life: 1 });
        if (sim.crimeEffects.length > 24) sim.crimeEffects.shift();
        // личное дело преступника: в карточке видно последнее дело
        if (!Array.isArray(p.crimeHistory)) p.crimeHistory = [];
        p.crimeHistory.push({ kind: C.kind, target: P.name, tick: sim.tickCount, result });
        if (p.crimeHistory.length > 6) p.crimeHistory.shift();
        C.stage = witnesses.length && Math.random() < 0.75 ? 'flee' : 'done';
        C.done = sim.tickCount;
        const str = `${CRIME_KINDS[C.kind].ic} ${p.name} — ${CRIME_KINDS[C.kind].name}: ${P.name} (${result})${witnesses.length ? `, видели ${witnesses.length}` : ' без свидетелей'}.`;
        addChronicle(str);
        if (C.kind === 'murder' && P.hp <= 0) {
            addChronicle(`🗡️ ${P.name} убит(а). Община ищет ${p.name}.`);
        }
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
        p.wanted = 0;
        p.crimeCool = sim.tickCount + DAY_TICKS * 6;
        if (p.crime) p.crime = null;
        if (p.life) p.life.act = 'idle';
        if (!sim.prison) sim.prison = { n: 0 };
        sim.prison.n = (sim.prison.n || 0) + 1;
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
        if (L.act !== 'crime' && L.act !== 'pursue') { crimeAbort(p, 'отвлёкся'); return; }
        if (L.walk) return;                                    // ещё идёт
        C.t += 1;
        if (C.stage === 'approach') {
            const P = sim.people.find((q) => q.id === C.targetId);
            if (!P || P.hp <= 0) { crimeAbort(p, 'жертва ушла'); return; }
            // если жертва отбежала — подойти заново
            const dest = C.kind === 'burglary' ? lifeHomePos(P) : { x: P.x, y: P.y };
            if (Math.hypot(dest.x - p.x, dest.y - p.y) > (CRIME_KINDS[C.kind].needClose + 24)) {
                lifeGo(p, L, 'crime', dest, 240);
                if (C.t > 900) crimeAbort(p, 'не догнал(а)');
                return;
            }
            C.stage = 'scene';
            L.dur = CRIME_KINDS[C.kind].dur; L.t = L.dur;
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
                p.x = lifeBuilding('prison').x + 30;
                p.y = lifeBuilding('prison').y + 40;
                psyImpulse(p, 'hope', 12);
                recordPersonCausalEvent(p, 23, 'Освобождён(а) по сроку', 'Суд', 7.4);
                addChronicle(`🚪 ${p.name} вышел(ла) на свободу.`);
            }
        }
        // стражи идут по следу
        for (const g of sim.people) {
            if ((g.role || '').includes('Страж') && g.crimeLead) crimeGuardTick(g);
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
