import io

SRC = "/home/user/evolution_sim_v3.html"
DST = "/home/user/evolution_sim_v4.html"

s = io.open(SRC, encoding="utf-8").read()
applied = []


def sub(tag, old, new, count=1):
    global s
    n = s.count(old)
    if n != count:
        raise SystemExit(f"[{tag}] якорь найден {n} раз(а), ожидалось {count}:\n{old[:260]}")
    s = s.replace(old, new, count)
    applied.append(tag)


# ============================================================ 1. ПАМЯТЬ: многоуровневая
sub("m-const",
"""    const LONG_TERM_IMPORTANCE_THRESHOLD = 5.5;""",
"""    const LONG_TERM_IMPORTANCE_THRESHOLD = 5.5;
    // --- память: четыре уровня и забывание ---
    // Рабочая (то, что «в голове» сейчас) → краткосрочная (сутки-двое) → долгосрочная
    // (месяцы, с силой и затуханием) → ключевые воспоминания (не стираются: первый дом,
    // смерть близкого, свадьба, пожар). Плюс воспоминания-триггеры: место, человек или
    // вид опасности возвращают эпизод в рабочую память и меняют решение.
    const MEM = {
        stmTtlBase: 8,               // проверок памяти до естественного забывания
        stmTtlStrong: 14,            // важное держится дольше
        ltmHalfTicks: 0,             // «полураспад» силы воспоминания — заполняется после DAY_TICKS
        ltmForgetBelow: 0.06,        // слабее — воспоминание вытесняется
        ltmMax: 40,                  // сколько эпизодов держит человек
        keyMax: 8,                   // ключевых воспоминаний
        keyImportance: 7.8,          // с какой значимости эпизод становится ключевым
        placeRadius: 170             // радиус «того самого места»
    };""")

sub("m-half",
"""    const DAY_TICKS = DAY_SEC * TPS;""",
"""    const DAY_TICKS = DAY_SEC * TPS;
    MEM.ltmHalfTicks = DAY_TICKS * 45;              // «полураспад» силы долгосрочного воспоминания""")

# ---- рабочая память и эпизоды
sub("m-episode",
"""    function recordPersonMemoryEntry(person, { eventId = 7, actorName = 'Мир', valence = 'neutral', importance = null, skillKey = null, shortText = '', longText = '' } = {}) {""",
"""    // Вспомогательное: без «сейчас» запись памяти бессмысленна
    function memNow() { return (typeof sim !== 'undefined' && sim.tickCount) ? sim.tickCount : 0; }
    // Рабочая память: максимум 4 актуальных мысли, старые вытесняются
    function memFocus(person, text, weight = 1) {
        if (!person) return;
        if (!Array.isArray(person.workMem)) person.workMem = [];
        person.workMem.unshift({ text, w: Number(weight.toFixed(2)), t: memNow() });
        if (person.workMem.length > 4) person.workMem.pop();
    }
    // Человек вспоминает эпизод: рабочая память + эмоциональный отклик.
    // Возвращает эпизод, чтобы вызывающий код мог на него отреагировать.
    function memRecall(person, entry, note = '') {
        if (!person || !entry) return null;
        const def = CAUSAL_EVENTS_26.find((e) => e.id === Number(entry.eventId ?? entry.id)) || CAUSAL_EVENTS_26[6];
        const imp = clampImportance0To10(entry.importance, def.importance);
        memFocus(person, note || `Вспомнил(а): ${entry.text || def.label}`, imp / 10);
        const k = imp >= MEM.keyImportance ? 1.4 : 1;
        if (def.weight < 0) { psyImpulse(person, 'fear', 6 * k); psyImpulse(person, 'anx', 5 * k); psyImpulse(person, 'safe', -4 * k); }
        else { psyImpulse(person, 'hope', 4 * k); psyImpulse(person, 'conf', 3 * k); psyImpulse(person, 'joy', 2 * k); }
        person.lastRecall = { text: entry.text || def.label, tick: memNow(), valence: def.weight >= 0 ? 'positive' : 'negative' };
        return entry;
    }
    // Проверка триггеров: место (избегаемое), человек (враг/друг) или вид опасности.
    function memCheckTriggers(p) {
        if (!p || !Array.isArray(p.longTermMemory) || !p.longTermMemory.length) return null;
        if (memNow() - (p.lastTriggerTick || -1e9) < DAY_TICKS * 0.3) return null;   // не чаще трети суток
        const L = p.life || {};
        // 1) место: стоит там, где случилась беда
        if (Array.isArray(p.avoid) && p.avoid.length) {
            for (const a of p.avoid) {
                if (Math.hypot(a.x - p.x, a.y - p.y) < MEM.placeRadius) {
                    const ep = p.longTermMemory.find((m) => m.place && Math.hypot(m.place.x - p.x, m.place.y - p.y) < MEM.placeRadius);
                    if (ep && !ep.dead && Math.random() < 0.5) {
                        p.lastTriggerTick = memNow();
                        return memRecall(p, ep, `Здесь когда-то: ${ep.text}`);
                    }
                }
            }
            // 2) опасность того же вида (волк рядом) — воспоминание о нападении
            for (const w of gfx.wild || []) {
                if (w.gone || w.kind !== 'wolf') continue;
                if (Math.hypot(w.x - p.x, w.y - p.y) > 220) continue;
                const ep = p.longTermMemory.find((m) => m.danger === 'wolf');
                if (ep && Math.random() < 0.25) { p.lastTriggerTick = memNow(); return memRecall(p, ep, 'Волк рядом — вспомнил(а), чем это кончалось'); }
            }
        }
        // 3) человек: увидел того, кто сделал больно или помог
        if (L && (L.act === 'social' || L.act === 'court' || L.act === 'share')) {
            const q = sim.people.find((x) => x.id === L.wid);
            if (q) {
                const ep = p.longTermMemory.find((m) => m.actor === q.name);
                if (ep && Math.random() < 0.4) { p.lastTriggerTick = memNow(); return memRecall(p, ep, `${q.name} напомнил(а) о прошлом`); }
            }
        }
        return null;
    }
    function recordPersonMemoryEntry(person, { eventId = 7, actorName = 'Мир', valence = 'neutral', importance = null, skillKey = null, shortText = '', longText = '' } = {}) {""")

# ---- усиленное закрепление в долгосрочной памяти: сила, дата, место, человек, опасность
sub("m-commit",
"""        const existingLong = person.longTermMemory.find((m) => m.signature === signature);
        if (existingLong) {
            existingLong.count += 1;
            existingLong.lastTick = sim.tickCount;
            existingLong.importance = clampImportance0To10(Math.max(existingLong.importance || 0, importance) + (importance >= 7 ? 0.3 : 0.1), importance);
            existingLong.text = `${resolvedLongText} (повторений: ${existingLong.count})`;
        } else {
            person.longTermMemory.unshift({
                signature, id: def.id, eventId: def.id, actorName,
                valence: resolvedValence, importance, text: resolvedLongText,
                count: 1, createdTick: sim.tickCount, lastTick: sim.tickCount
            });
            if (person.longTermMemory.length > 60) person.longTermMemory.pop();
        }""",
"""        const existingLong = person.longTermMemory.find((m) => m.signature === signature);
        if (existingLong) {
            existingLong.count += 1;
            existingLong.lastTick = sim.tickCount;
            existingLong.importance = clampImportance0To10(Math.max(existingLong.importance || 0, importance) + (importance >= 7 ? 0.3 : 0.1), importance);
            existingLong.strength = Math.min(4, Number(((existingLong.strength || 1) + 0.3).toFixed(2)));
            existingLong.text = `${resolvedLongText} (повторений: ${existingLong.count})`;
            if (!existingLong.place && person.avoid && person.avoid.length) { const a = person.avoid[person.avoid.length - 1]; existingLong.place = { x: a.x, y: a.y }; }
        } else {
            const lastPlace = (person.avoid && person.avoid.length) ? person.avoid[person.avoid.length - 1] : null;
            person.longTermMemory.unshift({
                signature, id: def.id, eventId: def.id, actorName,
                valence: resolvedValence, importance, text: resolvedLongText,
                count: 1, createdTick: sim.tickCount, lastTick: sim.tickCount,
                strength: Number(Math.min(3, importance / 3).toFixed(2)),
                place: lastPlace ? { x: lastPlace.x, y: lastPlace.y } : null,
                danger: /волк|звер|нападен|пожар|шторм/i.test(resolvedLongText) ? (/волк/i.test(resolvedLongText) ? 'wolf' : 'other') : null,
                deep: importance >= MEM.keyImportance
            });
            // ключевые воспоминания не вытесняются обычным лимитом — они отдельный список души
            if (!Array.isArray(person.keyMemory)) person.keyMemory = [];
            if (importance >= MEM.keyImportance) {
                person.keyMemory.unshift({ text: resolvedLongText, importance, tick: sim.tickCount, y: sim.year, valence: resolvedValence });
                if (person.keyMemory.length > MEM.keyMax) person.keyMemory.pop();
            }
            if (person.longTermMemory.length > MEM.ltmMax) {
                // вытесняем самое слабое и давнее, ключевые эпизоды не трогаем
                let wi = -1, ws = 1e9;
                for (let i = 0; i < person.longTermMemory.length; i++) {
                    const m = person.longTermMemory[i];
                    if (m.deep) continue;
                    const sc = (m.strength || 1) * (i > 0 ? 1 : 2);
                    if (sc < ws) { ws = sc; wi = i; }
                }
                if (wi > 0) person.longTermMemory.splice(wi, 1); else person.longTermMemory.pop();
            }
        }""")

# ---- затухание: сила падает, слабое забывается (удаляется или становится «смутным»)
sub("m-decay",
"""    function decayShortTermMemory(person) {""",
"""    // Забывание: постоянное, ежедневное. Слабое воспоминание тускнеет и однажды уходит,
    // сильное медленно слабеет, ключевое — только «затирается» в деталях, но остаётся.
    function decayLongTermMemory(person) {
        if (!person || !Array.isArray(person.longTermMemory)) return;
        const half = MEM.ltmHalfTicks;
        const keep = [];
        for (const m of person.longTermMemory) {
            if (m.deep) { m.strength = Math.max(0.9, (m.strength || 1)); keep.push(m); continue; }
            const dt = Math.max(0, sim.tickCount - (m.lastTick || m.createdTick || 0));
            const chanceDrop = Math.pow(0.5, dt / half);
            m.strength = Number(Math.max(0, (m.strength || 1) * chanceDrop).toFixed(3));
            if (m.strength >= MEM.ltmForgetBelow) keep.push(m);
            else if (!person._forgotten) { person._forgotten = []; }
            if (m.strength < MEM.ltmForgetBelow && Array.isArray(person._forgotten)) {
                person._forgotten.push({ text: m.text, tick: sim.tickCount });
                if (person._forgotten.length > 6) person._forgotten.shift();
            }
        }
        person.longTermMemory = keep;
    }
    function decayShortTermMemory(person) {""")

# ---- рабочая память чистится вместе с краткосрочной
sub("m-stm-decay",
"""        person.shortTermMemory = remaining;
    }""",
"""        person.shortTermMemory = remaining;
        // рабочая память стареет быстрее: мысль без подкрепления гаснет за полсуток
        if (Array.isArray(person.workMem)) {
            const wm = person.workMem.filter((w) => sim.tickCount - (w.t || 0) < DAY_TICKS * 0.5);
            person.workMem = wm.slice(0, 4);
        }
    }""")

# ---- память влияет на решения: долгосрочные воспоминания дают вес действию
sub("m-weights",
"""        if (Array.isArray(person.shortTermMemory) && person.shortTermMemory.length > 0) {""",
"""        // Долгосрочная память: эпизод с силой s и значимостью imp сдвигает выбор действия.
        // Так знание, полученное годами раньше, реально меняет поведение, а не лежит в списке.
        if (Array.isArray(person.longTermMemory) && person.longTermMemory.length) {
            let trauma = 0, blessing = 0;
            for (const m of person.longTermMemory) {
                const def = CAUSAL_EVENTS_26.find((e) => e.id === Number(m.eventId ?? m.id)) || CAUSAL_EVENTS_26[6];
                const imp = Math.max(0.2, clampImportance0To10(m.importance, 5) / 10);
                const s = Math.min(4, m.strength || 1);
                const w = (s * imp) / 4;
                const row = ACTION_AFFINITY_MATRIX[def.actionHint] || ACTION_AFFINITY_MATRIX.work;
                for (const a of Object.keys(scores)) scores[a] += (def.weight >= 0 ? 1 : -1) * w * (row[a] || 0) * 0.9;
                if (def.weight < 0) trauma += w; else blessing += w;
            }
            // пережитое плохое → осторожность (укрытие, помощь, меньше преступлений)
            scores.shelter += Math.min(0.5, trauma * 0.12);
            scores.help += Math.min(0.35, blessing * 0.1);
            scores.crime -= Math.min(0.4, trauma * 0.1);
            person.memTrauma = Number(trauma.toFixed(2)); person.memBlessing = Number(blessing.toFixed(2));
        }
        if (Array.isArray(person.shortTermMemory) && person.shortTermMemory.length > 0) {""")

# ---- где живёт память: инициализация
sub("m-init",
"""        p.rel = {}; p.goals = []; p.goal = 'food'; p.hist = []; p.avoid = [];""",
"""        p.rel = {}; p.goals = []; p.goal = 'food'; p.hist = []; p.avoid = [];
        if (!Array.isArray(p.workMem)) p.workMem = [];
        if (!Array.isArray(p.keyMemory)) p.keyMemory = [];
        if (!Array.isArray(p._forgotten)) p._forgotten = [];
        if (p.memRegrets === undefined) p.memRegrets = [];""")

sub("m-spawn",
"""            causalMemory: [],
            shortTermMemory: [],
            longTermMemory: [],""",
"""            causalMemory: [],
            shortTermMemory: [],
            longTermMemory: [],
            workMem: [],
            keyMemory: [],
            _forgotten: [],
            memRegrets: [],
            memAgenda: null,""")

# ---- события, которые должны оставлять след: место нападения волка
sub("m-wolf-place",
"""            recordPersonCausalEvent(p, 6, 'Нападение волка', 'Волк', 8.8); psyLog(p, 'Ранен(а) волком');""",
"""            recordPersonCausalEvent(p, 6, 'Нападение волка', 'Волк', 8.8); psyLog(p, 'Ранен(а) волком');
            // ключевое воспоминание получает точку на карте и вид опасности — потом сработает триггер
            const epW = (p.longTermMemory || []).find((m) => m.danger === 'wolf' || /волк/i.test(m.text || ''));
            if (epW) { epW.place = { x: p.x, y: p.y }; epW.danger = 'wolf'; epW.deep = true; }
            memFocus(p, 'Волк! Надо держаться ближе к домам', 1);""")

sub("m-fire-mem",
"""    function psyTheft(p) {""",
"""    // След в памяти от пожара (вызывается из системы пожаров)
    function memFireTrauma(p, x, y) {
        if (!p) return;
        recordPersonCausalEvent(p, 6, 'Пожар в посёлке', 'Огонь', 8.6);
        const ep = (p.longTermMemory || [])[0];
        if (ep) { ep.place = { x, y }; ep.deep = true; }
        if (!Array.isArray(p.avoid)) p.avoid = [];
        p.avoid.push({ x, y, u: sim.tickCount + DAY_TICKS * 6 });
        if (p.avoid.length > 4) p.avoid.shift();
        psyImpulse(p, 'fear', 35); psyImpulse(p, 'safe', -20);
        memFocus(p, 'Пожар! Надо тушить, пока не сгорело всё', 1);
    }
    function psyTheft(p) {""")

io.open(DST, "w", encoding="utf-8").write(s)
print(f"часть 1 (память): {len(applied)} правок -> {DST}")


# ============================================================ 2. ЦЕЛИ: подцели и измеримый прогресс
sub("g-const",
"""    const clamp100 = (v) => Math.max(0, Math.min(100, v));""",
"""    // Подцели и метрика прогресса для 13 целей ТЗ (эт. 4). Прогресс считается по реальному
    // состоянию мира, а не «на глаз»: запас еды в общине, число друзей, мастерство, деньги.
    const GOAL_METRIC = {
        food: (p) => [sim.resources.food, sim.people.length * 8 + 10, 'запас еды в общине'],
        shelter: (p) => [(p.homeIdx ?? -1) >= 0 ? 1 : 0, 1, 'свой угол в доме'],
        family: (p) => [p.partnerId ? 1 : (Object.values(p.rel || {}).reduce((m, r) => Math.max(m, (r.l || 0) / 100), 0)), 1, 'сближение с парой'],
        kids: (p) => [psyChildren(p).length, 3, 'детей в семье'],
        friends: (p) => [psyFriends(p).length, 3, 'друзей'],
        profession: (p) => [((p.skills?.craft || 0) + (p.skills?.survival || 0)) / 2, 3, 'мастерство'],
        wealth: (p) => [p.wealth || 0, 80, 'накопления'],
        respect: (p) => [p.rep || 0, 8, 'уважение общины'],
        help: (p) => [p.helps || 0, 8, 'помощь другим'],
        lead: (p) => [(p.councils || 0) + (p.rep || 0) * 0.5, 10, 'вес на сходе'],
        protect: (p) => [(p.patrols || 0) + (p.saved || 0) * 2, 8, 'охрана и спасения'],
        safety: (p) => [100 - (p.emo?.fear || 0), 100, 'спокойствие'],
        craft: (p) => [p.crafts || 0, 10, 'изделия']
    };
    // Подцели: три шага, каждый — проверка реального состояния (true = шаг закрыт)
    const GOAL_STEPS = {
        food: [['Есть запас на день', () => sim.resources.food >= sim.people.length * 2], ['Добыть и донести', (p) => (p.carry || 0) > 0 || sim.tickCount - (p.lastDeliver || -1e9) < DAY_TICKS], ['Запас на зиму', () => sim.resources.food >= sim.people.length * 14]],
        shelter: [['Получить место в доме', (p) => (p.homeIdx ?? -1) >= 0], ['Обжиться', (p) => (p.homeIdx ?? -1) >= 0 && (p.wealth || 0) > 5], ['Просторнее', () => (sim.homeBonus || 0) >= 1]],
        family: [['Найти того, кто нравится', (p) => Object.values(p.rel || {}).some((r) => (r.l || 0) > 30)], ['Сблизиться', (p) => Object.values(p.rel || {}).some((r) => (r.l || 0) > 55)], ['Создать пару', (p) => !!p.partnerId]],
        kids: [['Завести ребёнка', (p) => psyChildren(p).length > 0], ['Растить', (p) => psyChildren(p).some((c) => c.age < 18)], ['Поставить на ноги', (p) => psyChildren(p).some((c) => c.age >= 18)]],
        friends: [['Познакомиться', (p) => Object.keys(p.rel || {}).length > 0], ['Сблизиться', (p) => Object.values(p.rel || {}).some((r) => r.a > 15)], ['Дружба', (p) => psyFriends(p).length > 0]],
        profession: [['Взяться за дело', (p) => (p.skills?.craft || 0) > 0.5 || (p.skills?.survival || 0) > 0.5], ['Овладеть ремеслом', (p) => ((p.skills?.craft || 0) + (p.skills?.survival || 0)) / 2 > 1.2], ['Стать мастером', (p) => ((p.skills?.craft || 0) + (p.skills?.survival || 0)) / 2 > 2.2]],
        wealth: [['Первые деньги', (p) => (p.wealth || 0) > 5], ['Накопить', (p) => (p.wealth || 0) > 30], ['Богатство', (p) => (p.wealth || 0) > 70]],
        respect: [['Проявить себя', (p) => (p.rep || 0) > 1], ['Заслужить доверие', (p) => (p.rep || 0) > 3], ['Вес в общине', (p) => (p.rep || 0) > 6]],
        help: [['Помочь раз', (p) => (p.helps || 0) > 0], ['Помогать постоянно', (p) => (p.helps || 0) > 3], ['Стать опорой', (p) => (p.helps || 0) > 7]],
        lead: [['Говорить на сходе', (p) => (p.councils || 0) > 0], ['Быть услышанным', (p) => (p.councils || 0) > 2], ['Вести за собой', (p) => (p.councils || 0) > 5]],
        protect: [['Выйти в дозор', (p) => (p.patrols || 0) > 0], ['Охранять постоянно', (p) => (p.patrols || 0) > 3], ['Спасать людей', (p) => (p.saved || 0) > 0]],
        safety: [['Не бояться', (p) => (p.emo?.fear || 0) < 40], ['Чувствовать себя дома', (p) => (p.emo?.fear || 0) < 25], ['Полный покой', (p) => (p.emo?.fear || 0) < 12]],
        craft: [['Сделать орудие', (p) => (p.crafts || 0) > 0], ['Набить руку', (p) => (p.crafts || 0) > 3], ['Мастерская гордость', (p) => (p.crafts || 0) > 8]]
    };
    function goalProgress(p, k) {
        const m = GOAL_METRIC[k]; if (!m) return null;
        const [cur, tar, label] = m(p);
        const pct = Math.max(0, Math.min(1, tar > 0 ? cur / tar : 0));
        return { cur: Number(cur.toFixed(1)), tar, pct: Number(pct.toFixed(2)), label };
    }
    function goalSteps(p, k) {
        const arr = GOAL_STEPS[k]; if (!arr) return [];
        return arr.map(([t, f]) => { let done = false; try { done = !!f(p); } catch (_) { done = false; } return { t, done }; });
    }
    const clamp100 = (v) => Math.max(0, Math.min(100, v));""")

sub("g-plan",
"""        p.goals = Object.entries(W).sort((a, b) => b[1] - a[1]).slice(0, 3).map(([k, w]) => ({ k, w: Number(w.toFixed(2)) }));
        p.goal = p.goals[0].k;""",
"""        p.goals = Object.entries(W).sort((a, b) => b[1] - a[1]).slice(0, 3).map(([k, w]) => ({ k, w: Number(w.toFixed(2)) }));
        p.goal = p.goals[0].k;
        // прогресс и подцели: цель становится «работой» с видимыми шагами, а не подписью
        p.goalProg = {};
        for (const g of p.goals) p.goalProg[g.k] = goalProgress(p, g.k);
        p.goalSteps = goalSteps(p, p.goal);
        const done = p.goalSteps.filter((s) => s.done).length;
        p.memAgenda = done < p.goalSteps.length
            ? `Цель «${GOAL_LABEL[p.goal]}»: шаг ${done + 1} из ${p.goalSteps.length} — ${(p.goalSteps[done] || {}).t || ''}`
            : `Цель «${GOAL_LABEL[p.goal]}» выполнена — можно браться за следующую`;
        if (p.goals[0].w > 0.01 && sim.tickCount - (p.lastPlanLog || -1e9) > DAY_TICKS * 2) {
            p.lastPlanLog = sim.tickCount;
            memFocus(p, p.memAgenda, 0.6);
        }""")

# счётчики для прогресса целей
sub("g-counters",
"""            case 'patrol': sim.crimeIndex = Math.max(0, sim.crimeIndex - 0.4); break;""",
"""            case 'patrol': sim.crimeIndex = Math.max(0, sim.crimeIndex - 0.4); p.patrols = (p.patrols || 0) + 1; break;""")
sub("g-counters2",
"""            case 'craft': R.goods += 2.5; sim.toolStock = Math.min(8, (sim.toolStock || 0) + 1); econWorkDone(p, 'goods', 2.5); sk('craft', 0.025); break;""",
"""            case 'craft': R.goods += 2.5; sim.toolStock = Math.min(8, (sim.toolStock || 0) + 1); econWorkDone(p, 'goods', 2.5); sk('craft', 0.025); p.crafts = (p.crafts || 0) + 1; break;""")
sub("g-counters3",
"""            case 'heal': for (const q of sim.people) if (q !== p && Math.hypot(q.x - p.x, q.y - p.y) < 190) { q.hp = Math.min(100, q.hp + 12); q.morale = Math.min(100, q.morale + 1); } break;""",
"""            case 'heal': p.helps = (p.helps || 0) + 1; for (const q of sim.people) if (q !== p && Math.hypot(q.x - p.x, q.y - p.y) < 190) { q.hp = Math.min(100, q.hp + 12); q.morale = Math.min(100, q.morale + 1); } break;""")
sub("g-counters4",
"""            case 'council': p.rep = (p.rep || 0) + 1; sk('social', 0.02);""",
"""            case 'council': p.rep = (p.rep || 0) + 1; p.councils = (p.councils || 0) + 1; sk('social', 0.02);""")

# помощь едой тоже прогресс цели «помогать»
sub("g-help-count",
"""        if (isRelative(p, q) || q.id === p.partnerId) psyLog(q, `${p.name} накормил(а) меня`);""",
"""        p.helps = (p.helps || 0) + 1;
        if (isRelative(p, q) || q.id === p.partnerId) psyLog(q, `${p.name} накормил(а) меня`);""")

# цель влияет на поведение: недобранная цель даёт свой приоритет в решениях
sub("g-decide",
"""        const low = lifeLowStock(pop, si), foodRole = FOOD_ROLES.includes(p.role);""",
"""        // Недобранная цель подталкивает к нужному действию: не «декоративная подпись»,
        // а реальный приоритет в очереди решений.
        const gp = p.goalProg && p.goalProg[p.goal];
        const needy = !gp || gp.pct < 0.85;
        if (needy && p.goal === 'friends' && Math.random() < 0.5) return lifeSocial(p, L);
        if (needy && p.goal === 'profession' && p.role === 'Ремесленник' && Math.random() < 0.5) return lifeGo(p, L, 'craft', lifeSitePos(p, 'workshop'), 700);
        if (needy && (p.goal === 'help' || p.goal === 'protect') && p.carry >= 1) { const q = psyNeedy(p); if (q) { L.wid = q.id; return lifeGo(p, L, 'share', { x: q.x + 12, y: q.y + 6 }, 90); } }
        if (needy && p.goal === 'lead' && Math.random() < 0.35) return lifeGo(p, L, 'council', lifeSitePos(p, 'hall'), 500);
        const low = lifeLowStock(pop, si), foodRole = FOOD_ROLES.includes(p.role);""")

# память: триггеры и забывание ежедневно
sub("g-hooks",
"""                if ((sim.tickCount + i) % 120 === 0) decayShortTermMemory(p);""",
"""                if ((sim.tickCount + i) % 120 === 0) decayShortTermMemory(p);
                if ((sim.tickCount + i) % 600 === 0) { decayLongTermMemory(p); memCheckTriggers(p); }""")

# ============================================================ 3. UI: память и цели в карточке
sub("u-memory-panel",
"""        setHtml(memBody, psyCardHtml(p) + `
            <div>
                <div class="text-[10px] font-semibold text-amber-300">Краткосрочная (порог закрепления ≥ ${LONG_TERM_IMPORTANCE_THRESHOLD}/10):</div>""",
"""        const memAge = (t) => { const d = Math.max(0, sim.tickCount - (t || 0)) / DAY_TICKS; return d < 1 ? 'сегодня' : d < 2 ? 'вчера' : `${Math.round(d)} сут. назад`; };
        const workMemHtml = (p.workMem || []).slice(0, 3).map((w) => `<div class="text-[10px] text-cyan-200">💭 ${w.text}</div>`).join('') || '<div class="text-[10px] text-slate-400">Голова пуста</div>';
        const keyHtml = (p.keyMemory || []).slice(0, 4).map((m) => `<div class="text-[10px] ${m.valence === 'positive' ? 'text-emerald-200' : 'text-rose-200'}">★ Г${m.y}: ${m.text}</div>`).join('') || '<div class="text-[10px] text-slate-400">Главных воспоминаний пока нет</div>';
        const ltmAll = (p.longTermMemory || []).slice(0, 6).map((m) => `<div class="text-[10px] text-slate-300">• [сила ${(m.strength || 1).toFixed(2)} • зн.${m.importance}] ${m.text} <span class="text-slate-500">(${memAge(m.lastTick || m.createdTick)})</span></div>`).join('');
        const forgotten = (p._forgotten || []).slice(-2).map((f) => `<div class="text-[10px] text-slate-500 line-through">${f.text}</div>`).join('');
        const gp = (p.goalProg && p.goalProg[p.goal]) || null;
        const stepsHtml = (p.goalSteps || []).map((st) => `<div class="text-[10px] ${st.done ? 'text-emerald-300' : 'text-slate-300'}">${st.done ? '✔' : '○'} ${st.t}</div>`).join('');
        const goalsHtml = `<div class="rounded-lg bg-slate-900/45 border border-white/10 p-1.5 text-[10px] space-y-0.5 mt-1">
            <div class="font-semibold text-amber-300">🎯 Цель и подцели</div>
            <div>${GOAL_LABEL[p.goal] || p.goal}${gp ? ` — ${Math.round(gp.pct * 100)}% (${gp.cur}/${gp.tar} ${gp.label})` : ''}</div>
            ${gp ? `<div><span style="display:inline-block;width:100%;height:5px;background:rgba(255,255,255,.15);border-radius:3px"><span style="display:block;width:${Math.round(gp.pct * 100)}%;height:5px;background:#fbbf24;border-radius:3px"></span></span></div>` : ''}
            ${stepsHtml}
            <div class="text-slate-400">Следом: ${(p.goals || []).slice(1).map((g) => GOAL_LABEL[g.k]).join(' → ') || '—'}</div>
        </div>`;
        setHtml(memBody, psyCardHtml(p) + `
            <div class="rounded-lg bg-slate-900/45 border border-white/10 p-1.5 space-y-0.5">
                <div class="text-[10px] font-semibold text-cyan-300">💭 Рабочая память (что в голове сейчас)</div>
                ${workMemHtml}
            </div>
            ${goalsHtml}
            <div class="rounded-lg bg-slate-900/45 border border-white/10 p-1.5 space-y-0.5">
                <div class="text-[10px] font-semibold text-amber-200">⭐ Ключевые воспоминания</div>
                ${keyHtml}
            </div>
            <div class="rounded-lg bg-slate-900/45 border border-white/10 p-1.5 space-y-0.5">
                <div class="text-[10px] font-semibold text-emerald-300">📚 Долгосрочная (сила затухает со временем)</div>
                ${ltmAll || '<div class="text-[10px] text-slate-400">Пока ничего не закрепилось</div>'}
                ${forgotten ? `<div class="text-[10px] text-slate-500 pt-0.5 border-t border-white/10">Забыто:</div>${forgotten}` : ''}
            </div>
            <div>
                <div class="text-[10px] font-semibold text-amber-300">Краткосрочная (порог закрепления ≥ ${LONG_TERM_IMPORTANCE_THRESHOLD}/10):</div>""")

io.open(DST, "w", encoding="utf-8").write(s)
print(f"часть 2 (цели + UI памяти): {len(applied)} правок")


# ============================================================ 4. КОЛЛЕКТИВНАЯ САМООРГАНИЗАЦИЯ: пожар, тушение, спасение, работы
sub("c-const",
"""    const ECO_TICK_EVERY = 15;""",
"""    // --- общественная самоорганизация (эт. 11) ---
    // Пожар — не кнопка, а процесс: очаг горит, расползается по лесу и домам, тушится водой,
    // а жители сами решают, кто бежит тушить (смелые и дисциплинированные), кто спасает
    // раненых, а кто уводит детей. Общественные работы — общий сбор на расчистку завала.
    const FIRE = { spreadEvery: 90, spreadChance: 0.22, douseRate: 0.42, radius: 26, smokeEvery: 45 };
    const COMMUNITY = { собраниеEvery: SEASON_TICKS, workPrompt: 0.00018, festivalMin: DAY_TICKS * 8 };
    const ECO_TICK_EVERY = 15;""")

sub("c-state",
"""    // ---------- Объёмные значки состояния над жителями ----------""",
"""    // ---------- Объёмные значки состояния над жителями ----------
    // значки для новых общественных состояний""")

sub("c-st-badges",
"""        council: { k: 'council', g: '🗣️', c: '#3b82f6', t: 'Выступает на сходе' },""",
"""        council: { k: 'council', g: '🗣️', c: '#3b82f6', t: 'Выступает на сходе' },
        firefight: { k: 'firefight', g: '🧯', c: '#ef4444', t: 'Тушит пожар', pulse: 1 },
        rescue: { k: 'rescue', g: '🚑', c: '#f97316', t: 'Спасает раненого', pulse: 1 },
        evacuate: { k: 'evacuate', g: '🏃', c: '#eab308', t: 'Уводит людей от огня' },
        workday: { k: 'workday', g: '⛏️', c: '#22c55e', t: 'На общественных работах' },
        festival: { k: 'festival', g: '🎉', c: '#f472b6', t: 'На празднике' },""")

# ---- ядро системы
sub("c-core",
"""    // ---- принятие решения ----""",
"""    // =====================================================================
    // 5c2. КОЛЛЕКТИВНАЯ САМООРГАНИЗАЦИЯ: пожары, спасение, работы, праздники, слухи
    // =====================================================================
    function colInit() {
        if (!sim.col) {
            sim.col = {
                fires: [], firesTotal: 0, doused: 0, saved: 0, evacuated: 0,
                works: [], worksDone: 0, festivals: 0, rumors: 0, rumorsTrue: 0,
                traditions: [], lastFestival: 0, lastWork: 0, lastRumor: 0, heroic: 0
            };
        }
        return sim.col;
    }
    function colNearestTree(x, y, r) {
        let best = null, bd = 1e9;
        for (const t of gfx.trees || []) {
            if (t.hide || t.type === 'rock' || t.type === 'bush') continue;
            const d = Math.hypot(t.x - x, t.y - y);
            if (d < r && d < bd) { bd = d; best = t; }
        }
        return best;
    }
    // Пожар рождается сам: от сухой грозы, от искры костра, от молнии в сухостой.
    function colIgnite(opts = {}) {
        const C = colInit();
        if (C.fires.length >= 3) return null;
        let x = opts.x, y = opts.y;
        if (x === undefined) {
            const trees = (gfx.trees || []).filter((t) => !t.hide && t.type !== 'rock');
            if (!trees.length) return null;
            const t = trees[(Math.random() * trees.length) | 0];
            x = t.x; y = t.y;
        }
        const f = {
            id: 'fire' + (sim.fireSeq = (sim.fireSeq || 0) + 1),
            x, y, r: opts.r || FIRE.radius, life: 1, growth: 0,
            cause: opts.cause || 'искра костра', spread: 0,
            dousedBy: {}, born: sim.tickCount,
            wind: sim.weather === 'Шторм' ? 1.4 : sim.weather === 'Дождь' ? 0.45 : 1
        };
        C.fires.push(f); C.firesTotal++;
        addChronicle(opts.cause === 'гроза' ? `🔥 Гроза подожгла сухостой (${Math.round(x)}, ${Math.round(y)}).` : `🔥 В лесу занялось: ${f.cause}.`);
        for (const p of sim.people) if (Math.hypot(p.x - x, p.y - y) < 700) memFireTrauma(p, x, y);
        return f;
    }
    // Тушение: вода в руках, руки и расстояние решают. Каждый вклад виден в списке.
    function colDouse(p, f) {
        const C = colInit();
        const carryWater = (p.carryWater || 0) > 0;
        const power = (carryWater ? 1.6 : 0.7) * (1 + (p.skills?.survival || 0) * 0.12) * emoMul(p);
        f.life -= FIRE.douseRate * power / Math.max(1, 1 + C.fires.length * 0.3);
        f.dousedBy[p.id] = (f.dousedBy[p.id] || 0) + 1;
        if (carryWater) p.carryWater = Math.max(0, p.carryWater - 1);
        p.firefights = (p.firefights || 0) + 1;
        p.energy = Math.max(0, p.energy - 1.2);
        return f.life <= 0;
    }
    // Распространение: ветер, сухость и лес рядом. Дома тоже загораются.
    function colSpread(f) {
        if (f.life <= 0) return;
        const near = colNearestTree(f.x, f.y, f.r * 3.2);
        const dry = sim.seasonIndex === 1 || sim.seasonIndex === 2 ? 1 : 0.5;
        if (near && Math.random() < FIRE.spreadChance * dry * f.wind) {
            f.r = Math.min(90, f.r + 4);
            // огонь перекидывается на конкретный дом — тогда его видно и можно защитить
            if (Math.random() < 0.12) {
                const h = (gfx.houses || []).find((hh) => hh.minLevel <= (sim.settlement?.stageLevel || 3) && Math.hypot(hh.x - f.x, hh.y - f.y) < 240);
                if (h && !h.burning) {
                    h.burning = sim.tickCount;
                    addChronicle('🏠 Огонь перекинулся на жилой дом!');
                }
            }
            f.spread++;
        }
    }
    function colBurningHouse() {
        const lvl = sim.settlement?.stageLevel || 1;
        return (gfx.houses || []).find((h) => h.burning && h.minLevel <= lvl) || null;
    }
    function colTick() {
        const C = colInit();
        // 1) естественное возгорание — редко и по делу
        if (!C.fires.length && Math.random() < 0.00002) {
            const cause = sim.weather === 'Шторм' ? 'гроза' : (sim.seasonIndex === 1 ? 'искра от костра' : 'непотушенный костёр');
            colIgnite({ cause });
        }
        for (const f of C.fires) {
            if (f.life <= 0) continue;
            f.growth += 1;
            // без тушения пожар живёт ~2 суток и выжигает участок
            f.life -= 1 / (DAY_TICKS * 2);
            if (sim.tickCount % FIRE.spreadEvery === 0) colSpread(f);
            if (f.life <= 0) {
                addScorch(f.x, f.y);
                addChronicle('🌫️ Пожар выгорел сам — лес на этом месте чёрный.');
            }
        }
        // 2) дома: горят, пока их не потушат
        const bh = colBurningHouse();
        if (bh) {
            bh.burnT = (bh.burnT || 0) + 1;
            if (bh.burnT > DAY_TICKS * 1.2) {
                bh.burning = 0; bh.burnT = 0;
                addChronicle('🏚️ Дом выгорел: семья осталась без крова.');
                sim.resources.wood = Math.max(0, sim.resources.wood - 6);
                for (const p of sim.people) if (p.homeIdx >= 0 && (gfx.houses[p.homeIdx] === bh)) { p.homeIdx = -1; psyImpulse(p, 'sad', 30); }
            }
        }
        // 3) убрать потушенные
        const burning = C.fires.filter((f) => f.life > 0);
        if (burning.length !== C.fires.length) {
            for (const f of C.fires) {
                if (f.life > 0) continue;
                C.doused++;
                const heroes = Object.keys(f.dousedBy || {});
                if (heroes.length >= 3) {
                    C.heroic++;
                    const names = heroes.slice(0, 3).map((id) => (sim.people.find((q) => q.id === id) || {}).name).filter(Boolean);
                    addChronicle(`🧯 Пожар потушен общими силами: ${names.join(', ')} и ещё ${Math.max(0, heroes.length - 3)}.`);
                    for (const id of heroes) {
                        const q = sim.people.find((x) => x.id === id); if (!q) continue;
                        q.saved = (q.saved || 0) + 0; q.rep = (q.rep || 0) + 0.5;
                        recordPersonCausalEvent(q, 12, 'Тушил пожар вместе со всеми', 'Община', 7.2);
                    }
                } else if (heroes.length) addChronicle('🧯 Пожар потушен.');
            }
            C.fires = burning;
        }
    }
    // Житель решает идти тушить: смелость, дисциплина и близость
    function colWantsFirefight(p) {
        const C = colInit();
        if (!C.fires.length || !isAdult(p)) return null;
        let f = null, bd = 1e9;
        for (const x of C.fires) { const d = Math.hypot(x.x - p.x, x.y - p.y); if (d < bd) { bd = d; f = x; } }
        const brave = trv(p, 'courage') * 0.6 + trv(p, 'discipline') * 0.25 + trv(p, 'kindness') * 0.15;
        if (bd > 900) return null;
        // боятся огня те, у кого остался след пожара в памяти
        const fearMul = (p.longTermMemory || []).some((m) => /пожар/i.test(m.text || '')) ? 0.62 : 1;
        if (Math.random() > brave * fearMul * 0.9) return null;
        return f;
    }
    // Спасение: раненый или потерявший дом рядом — ведут к лекарю/дому
    function colWantsRescue(p) {
        if (!isAdult(p)) return null;
        if (trv(p, 'empathy') + trv(p, 'kindness') < 0.85) return null;
        let best = null, bd = 1e9;
        for (const q of sim.people) {
            if (q === p || q.hp > 34) continue;
            const d = Math.hypot(q.x - p.x, q.y - p.y);
            if (d < 260 && d < bd) { bd = d; best = q; }
        }
        return best;
    }
    // Общественные работы: завал, расчистка, общий сбор
    function colStartWork(reason) {
        const C = colInit();
        if (C.works.length) return null;
        const st = lifeBuilding('hall');
        const w = { id: 'w' + (sim.workSeq = (sim.workSeq || 0) + 1), x: st.x + (Math.random() - 0.5) * 90, y: st.y + 40 + (Math.random() - 0.5) * 60, reason, need: 3 + ((Math.random() * 3) | 0), done: 0, born: sim.tickCount, crew: {} };
        C.works.push(w);
        C.lastWork = sim.tickCount;
        addChronicle(`⛏️ Община собирается на общие работы: ${reason}.`);
        return w;
    }
    function colJoinWork(p) {
        const C = colInit();
        const w = C.works[0];
        if (!w) return null;
        if (!isAdult(p)) return null;
        const diligence = trv(p, 'diligence') * 0.6 + trv(p, 'discipline') * 0.4;
        if (Math.random() > diligence * 0.8) return null;
        return w;
    }
    // ---- слухи ----
    // Слух рождается у одного жителя и расходится по разговорам. Он может быть правдой
    // и неправдой: у неправды есть шанс «опровергнуться», когда человек увидит сам.
    function colRumorSource() {
        const kinds = [];
        if ((sim.eco?.outbreaks || 0) > 0) kinds.push({ t: 'В лесу звери болеют — говорят, заразно', true: true, id: 'disease' });
        if ((sim.col?.firesTotal || 0) > 0) kinds.push({ t: 'Огонь в лесу неспроста — кто-то балует с костром', true: false, id: 'fireblame' });
        if (sim.resources.food > sim.people.length * 12) kinds.push({ t: 'Запас на зиму уже большой — переживём холода', true: true, id: 'harvest' });
        if (sim.resources.food < sim.people.length * 4) kinds.push({ t: 'Еды на всех не хватит — надо искать дальше', true: true, id: 'hunger' });
        if ((sim.col?.works?.length || 0) > 0) kinds.push({ t: 'На работах платят добавочный пай', true: Math.random() < 0.5, id: 'pay' });
        if (sim.weather === 'Шторм' || sim.seasonIndex === 3) kinds.push({ t: 'Будет большая буря — крыши надо укрепить', true: Math.random() < 0.6, id: 'storm' });
        if (!kinds.length) kinds.push({ t: 'Рядом ходит волк — говорят, нападал на скот', true: (sim.eco?.hunted || 0) > 0, id: 'wolf' });
        expectedReturn: return kinds[(Math.random() * kinds.length) | 0];
    }
    function colRunRumor() {
        const C = colInit();
        const src = colRumorSource();
        const speaker = sim.people[(Math.random() * sim.people.length) | 0];
        if (!speaker || !src) return null;
        const r = { t: src.t, truth: src.truth, id: src.id, from: speaker.id, born: sim.tickCount, heard: [speaker.id], believes: {} };
        r.believes[speaker.id] = 1;
        C.rumors++; if (src.truth) C.rumorsTrue++;
        C.lastRumor = sim.tickCount;
        sim.rumor = r;
        psyLog(speaker, `Пустил(а) слух: «${src.t}»`);
        memFocus(speaker, `Слух: ${src.t}`, 0.7);
        addChronicle(`🗣️ Слух в общине: «${src.t}» (${src.truth ? 'похоже на правду' : 'похоже, выдумка'}).`);
        return r;
    }
    // Слух расходится при разговорах: psyMeet вызывает после сближения.
    function colSpreadRumor(p, q) {
        const r = sim.rumor;
        if (!r || sim.tickCount - r.born > DAY_TICKS * 4) return;
        if (!r.believes[p.id] || r.believes[q.id]) return;
        // верят тем, кому доверяют
        const rel = p.rel && p.rel[q.id];
        const trust = rel ? Math.max(0.15, (rel.t || 30) / 100) : 0.35;
        if (Math.random() > 0.35 + trust * 0.5) return;
        r.believes[q.id] = 1; r.heard.push(q.id);
        const mood = (p.tr?.anxiety || 0.5);
        psyImpulse(q, 'anx', r.truth ? 3 : 6 * mood);
        memFocus(q, `Услышал(а): «${r.t}»`, 0.6);
        recordPersonMemoryEntry(q, { eventId: 15, actorName: p.name, importance: 4.2, shortText: `Слух: ${r.t}`, longText: `Слух от ${p.name}: ${r.t}` });
        // опровержение: человек, который видит сам, что это не так
        if (!r.truth && Math.random() < 0.25) {
            psyImpulse(q, 'conf', 4);
            psyLog(q, `Понял(а), что слух «${r.t}» — неправда`);
            memFocus(q, 'Слух оказался выдумкой', 0.6);
            colRumorDeny(r);
        }
        if (Object.keys(r.believes).length >= Math.max(4, sim.people.length * 0.6)) {
            addChronicle(`🗣️ Слух разошёлся по всей общине: «${r.t}».`);
            sim.rumor = null;
        }
    }
    function colRumorDeny(r) {
        const C = colInit();
        C.denied = (C.denied || 0) + 1;
        if (Math.random() < 0.5) addChronicle('🗣️ Слух оказался выдумкой — община это поняла.');
        sim.rumor = null;
    }
    // ---- праздники и традиции ----
    // Праздник приходит сам: по урожаю, по окончанию работ, по общему подъёму настроения.
    function colMaybeFestival() {
        const C = colInit();
        if (sim.tickCount - C.lastFestival < COMMUNITY.festivalMin) return null;
        const avgMorale = sim.people.reduce((a, p) => a + (p.morale || 50), 0) / Math.max(1, sim.people.length);
        const reasons = [];
        if (sim.seasonIndex === 2 && sim.resources.food > sim.people.length * 10) reasons.push('праздник урожая');
        if (sim.seasonIndex === 0) reasons.push('встреча весны');
        if (C.worksDone > 0 && sim.tickCount - C.lastWork > DAY_TICKS) reasons.push('окончание общих работ');
        if (avgMorale > 66) reasons.push('хорошее настроение общины');
        if (!reasons.length || Math.random() > 0.5) return null;
        const reason = reasons[(Math.random() * reasons.length) | 0];
        C.festivals++; C.lastFestival = sim.tickCount;
        const st = lifeBuilding('hall');
        sim.festival = { reason, until: sim.tickCount + DAY_TICKS * 0.6, x: st.x, y: st.y + 20 };
        addChronicle(`🎉 Праздник: ${reason}. Все собираются у общего очага.`);
        for (const p of sim.people) {
            psyImpulse(p, 'joy', 16); psyImpulse(p, 'lonely', -20); psyImpulse(p, 'stress', -12);
            memFocus(p, `Праздник (${reason})`, 0.8);
            recordPersonCausalEvent(p, 19, `Праздник: ${reason}`, 'Община', 5.4);
        }
        // традиция: повторяющийся праздник закрепляется как обычай общины
        const same = C.traditions.find((t) => t.name === reason);
        if (same) { same.count++; same.strength = Math.min(5, same.strength + 0.5); }
        else C.traditions.push({ name: reason, count: 1, strength: 1, since: sim.year });
        if (same && same.count === 3) addChronicle(`📜 У общины появилась традиция: ${reason}.`);
        return sim.festival;
    }
    // Традиции дают постоянный, но небольшой эффект
    function colTraditionBonus(p) {
        const C = colInit();
        const t = C.traditions || [];
        if (!t.length) return 0;
        return Math.min(6, t.reduce((a, x) => a + x.strength * 0.6, 0));
    }
    // Ежедневный тик общественной жизни
    function colDay() {
        const C = colInit();
        if ((sim.col?.fires || []).length) C.fireDays = (C.fireDays || 0) + 1;
        if (Math.random() < 0.22) colRunRumor();
        colMaybeFestival();
        if (!C.works.length && sim.tickCount - (C.lastWork || 0) > DAY_TICKS * 3 && Math.random() < 0.3) {
            const reasons = ['расчистить завал после бури', 'починить общий навес', 'вырыть новую яму для припасов', 'расчистить дорогу к полю'];
            colStartWork(reasons[(Math.random() * reasons.length) | 0]);
        }
        // работы живут не дольше двух суток, иначе «висят» вечно
        if (C.works.length && sim.tickCount - C.works[0].born > DAY_TICKS * 2) {
            const w = C.works.shift();
            if (w.done > 0) { C.worksDone++; addChronicle('⛏️ Общие работы завершены, община довольна.'); }
        }
        if (sim.festival && sim.tickCount > sim.festival.until) sim.festival = null;
    }

    // ---- принятие решения ----""")

io.open(DST, "w", encoding="utf-8").write(s)
print(f"часть 3 (самоорганизация): {len(applied)} правок")


# ============================================================ 5. СВЯЗКА С ЖИЗНЬЮ ЖИТЕЛЕЙ
# действия и подписи
sub("l-labels",
"""        play: 'Играет рядом с семьёй', flee: 'Бежит в укрытие от опасности', share: 'Делится едой с близким', council: 'Выступает на сходе общины', wander: 'Бродит, ищет, чем заняться', idle: 'Думает'""",
"""        play: 'Играет рядом с семьёй', flee: 'Бежит в укрытие от опасности', share: 'Делится едой с близким', council: 'Выступает на сходе общины', wander: 'Бродит, ищет, чем заняться', idle: 'Думает',
        firefight: 'Тушит пожар', rescue: 'Спасает раненого', evacuate: 'Уводит людей от огня', workparty: 'На общественных работах', festivity: 'Празднует со всеми', water: 'Бежит за водой'""")

sub("l-action",
"""    const LIFE_ACTION = { sleep: 'rest', home: 'rest', shelter: 'shelter', eat: 'eat', eatcarry: 'eat', forage: 'work', hunt: 'work', farm: 'work', chop: 'work', craft: 'work', maketool: 'work', taketool: 'work', study: 'work', trade: 'work', bake: 'work', build: 'work', heal: 'work', patrol: 'work', deliver: 'work', court: 'help', social: 'help', share: 'help', council: 'work', flee: 'shelter' };""",
"""    const LIFE_ACTION = { sleep: 'rest', home: 'rest', shelter: 'shelter', eat: 'eat', eatcarry: 'eat', forage: 'work', hunt: 'work', farm: 'work', chop: 'work', craft: 'work', maketool: 'work', taketool: 'work', study: 'work', trade: 'work', bake: 'work', build: 'work', heal: 'work', patrol: 'work', deliver: 'work', court: 'help', social: 'help', share: 'help', council: 'work', flee: 'shelter',
        firefight: 'help', rescue: 'help', evacuate: 'help', workparty: 'work', festivity: 'rest', water: 'work' };""")

sub("l-mapping",
"""    const ST_BY_ACT = { eat: 'eat', eatcarry: 'eat', forage: 'forage', hunt: 'hunt', farm: 'farm', chop: 'chop', craft: 'craft', maketool: 'tool', taketool: 'tool', study: 'study', trade: 'trade', bake: 'craft', build: 'craft', heal: 'heal', patrol: 'patrol', deliver: 'deliver', play: 'play', home: 'home', shelter: 'home', social: 'social', court: 'court', wander: 'wander', share: 'share', council: 'council', flee: 'fear' };""",
"""    const ST_BY_ACT = { eat: 'eat', eatcarry: 'eat', forage: 'forage', hunt: 'hunt', farm: 'farm', chop: 'chop', craft: 'craft', maketool: 'tool', taketool: 'tool', study: 'study', trade: 'trade', bake: 'craft', build: 'craft', heal: 'heal', patrol: 'patrol', deliver: 'deliver', play: 'play', home: 'home', shelter: 'home', social: 'social', court: 'court', wander: 'wander', share: 'share', council: 'council', flee: 'fear',
        firefight: 'firefight', rescue: 'rescue', evacuate: 'evacuate', workparty: 'workday', festivity: 'festival', water: 'workday' };""")

# бегущий за водой держит ведро
sub("l-lifeInit",
"""        if (p.tool === undefined) p.tool = 0;""",
"""        if (p.tool === undefined) p.tool = 0;
        if (p.carryWater === undefined) p.carryWater = 0;
        if (p.firefights === undefined) p.firefights = 0;
        if (p.saved === undefined) p.saved = 0;""")

# ---- решение: пожар важнее всего
sub("l-decide",
"""        L.firm = null;
        const sun = sunNow(), night = sun < -0.45;""",
"""        L.firm = null;
        const sun = sunNow(), night = sun < -0.45;
        // === ОБЩЕСТВЕННЫЕ ПРИОРИТЕТЫ: пожар перебивает всё, работы и праздники — нет ===
        const fire = (sim.col && sim.col.fires && sim.col.fires.length) ? sim.col.fires[0] : null;
        if (fire) {
            // кто-то тушит, кто-то спасает, кто-то уводит детей — не все бегут в одну точку
            const victim = colWantsRescue(p);
            if (victim && Math.random() < 0.6) { L.wid = victim.id; return lifeGo(p, L, 'rescue', { x: victim.x + 10, y: victim.y + 6 }, 200); }
            if (!adult && Math.random() < 0.7) return lifeGo(p, L, 'evacuate', lifeHomePos(p), 240);
            const f = colWantsFirefight(p);
            if (f) {
                // сначала вода, потом огонь: без ведра тушат плохо
                if ((p.carryWater || 0) <= 0 && Math.random() < 0.35) return lifeGo(p, L, 'water', lifeNearestWaterPos(p), 180);
                if (Math.hypot(f.x - p.x, f.y - p.y) > 46) return lifeGo(p, L, 'firefight', { x: f.x + (Math.random() - 0.5) * 34, y: f.y + (Math.random() - 0.5) * 34 }, 200);
                return lifeGo(p, L, 'firefight', { x: f.x, y: f.y }, 60);
            }
            if (p.emo && p.emo.fear > 60) return lifeGo(p, L, 'shelter', lifeHomePos(p), 300);
        }
        if (sim.festival && sim.tickCount < sim.festival.until && Math.random() < 0.7) {
            return lifeGo(p, L, 'festivity', { x: sim.festival.x + (Math.random() - 0.5) * 60, y: sim.festival.y + (Math.random() - 0.5) * 40 }, 220);
        }
        const work = (sim.col && sim.col.works && sim.col.works.length) ? colJoinWork(p) : null;
        if (work && Math.random() < 0.55) return lifeGo(p, L, 'workparty', { x: work.x + (Math.random() - 0.5) * 40, y: work.y + (Math.random() - 0.5) * 30 }, 300);""")

# ---- прибытие: действия получают эффект
sub("l-arrive",
"""            case 'hunt': lifeHuntStrike(p, L); break;""",
"""            case 'hunt': lifeHuntStrike(p, L); break;
            case 'water': p.carryWater = 2; L.t = 60; break;
            case 'firefight': {
                const C = colInit();
                const f = C.fires[0];
                if (!f) { L.t = 1; break; }
                if (Math.hypot(f.x - p.x, f.y - p.y) > 60) { L.walk = true; L.t = 40; break; }
                const out = colDouse(p, f);
                L.t = 30;
                if (out) addChronicle(`🧯 ${p.name} залил(а) последний очаг.`);
                break;
            }
            case 'rescue': {
                const q = sim.people.find((x) => x.id === L.wid);
                if (q && Math.hypot(q.x - p.x, q.y - p.y) < 60 && q.hp < 60) {
                    q.hp = Math.min(100, q.hp + 8); p.saved = (p.saved || 0) + 1;
                    if (sim.col) sim.col.saved = (sim.col.saved || 0) + 1;
                    psyImpulse(q, 'hope', 10); psyImpulse(q, 'safe', 6);
                    recordPersonCausalEvent(q, 12, `${p.name} вытащил(а) меня из беды`, p.name, 9.2);
                    if (p.skills) p.skills.social = Number(Math.min(5, (p.skills.social || 0) + 0.02).toFixed(2));
                    if (Math.random() < 0.3) addChronicle(`🚑 ${p.name} вытащил(а) ${q.name} из беды.`);
                    L.t = 90;
                } else L.t = 20;
                break;
            }
            case 'workparty': {
                const C = colInit();
                const w = C.works[0];
                if (w) { w.done++; w.crew[p.id] = 1; sim.resources.goods += 0.6; p.hunger = Math.min(100, p.hunger + 1.5); }
                L.t = 120;
                if (w && w.done >= w.need) {
                    C.worksDone++; addChronicle(`⛏️ Общие работы «${w.reason}» выполнены (${Object.keys(w.crew).length} чел.).`);
                    for (const id of Object.keys(w.crew)) {
                        const q = sim.people.find((x) => x.id === id); if (!q) continue;
                        q.rep = (q.rep || 0) + 0.4; psyImpulse(q, 'satis', 8);
                        recordPersonCausalEvent(q, 12, `Общие работы: ${w.reason}`, 'Община', 6.0);
                    }
                    C.works.shift();
                }
                break;
            }
            case 'festivity': { psyImpulse(p, 'joy', 8); psyMeet(p, sim.people[(Math.random() * sim.people.length) | 0] || p, 'chat'); L.t = 160; break; }
            case 'evacuate': { psyImpulse(p, 'safe', 6); L.t = 120; break; }""")

# ---- завершение: счётчики
sub("l-finish",
"""            case 'patrol': sim.crimeIndex = Math.max(0, sim.crimeIndex - 0.4); p.patrols = (p.patrols || 0) + 1; break;""",
"""            case 'patrol': sim.crimeIndex = Math.max(0, sim.crimeIndex - 0.4); p.patrols = (p.patrols || 0) + 1; break;
            case 'water': p.carryWater = 2; break;""")

# ---- слух расходится при разговорах
sub("l-rumor-spread",
"""        psyPrune(p); psyPrune(q);""",
"""        if (sim.rumor) { try { colSpreadRumor(p, q); } catch (_) {} }
        psyPrune(p); psyPrune(q);""")

# ---- эмоции и настроение: традиции добавляют устойчивости, страх огня давит
sub("l-emo",
"""        p.morale = clamp100(0.45 * e.satis + 0.3 * e.joy + 0.25 * (100 - e.stress));""",
"""        // память и традиции прямо влияют на настроение: пережитое плохое тянет вниз,
        // обычаи общины — вверх (небольшим, но постоянным образом)
        const trad = colTraditionBonus(p);
        if (trad) { e.joy = clamp100(e.joy + trad * 0.05); e.hope = clamp100(e.hope + trad * 0.04); }
        if (p.memTrauma) { e.anx = clamp100(e.anx + p.memTrauma * 0.25); }
        p.morale = clamp100(0.45 * e.satis + 0.3 * e.joy + 0.25 * (100 - e.stress) + trad * 0.5);""")

# ---- тик общественной жизни и пожаров в runTicks
sub("l-hooks",
"""            if (sim.tickCount % DAY_TICKS === 0) { dailyHealthUpkeep(); econDay(); }""",
"""            colTick();
            if (sim.tickCount % DAY_TICKS === 0) { dailyHealthUpkeep(); econDay(); colDay(); }""")

# ---- вода: позиция ближайшего берега/озера (бассейн у посёлка)
sub("l-water-pos",
"""    function lifeWanderPos(p, R = 150) {""",
"""    // Ближайшая вода: берег озера или моря — за ней бегут с ведром на пожар
    function lifeNearestWaterPos(p) {
        const st = lifeBuilding('market');
        for (let i = 0; i < 26; i++) {
            const ang = (i / 26) * 6.2832, r = 260 + i * 46;
            const x = st.x + Math.cos(ang) * r, y = st.y + Math.sin(ang) * r;
            if (x < 80 || y < 80 || x > WORLD_SIZE - 80 || y > WORLD_SIZE - 80) continue;
            if (!isLandAt(x, y)) {
                // нашли воду — встаём на берег рядом
                const bx = st.x + Math.cos(ang) * (r - 50), by = st.y + Math.sin(ang) * (r - 50);
                if (isLandAt(bx, by)) return { x: bx, y: by };
            }
        }
        return { x: p.x, y: p.y };
    }
    function lifeWanderPos(p, R = 150) {""")

io.open(DST, "w", encoding="utf-8").write(s)
print(f"часть 4 (связка с жизнью): {len(applied)} правок")


# ============================================================ 6. РЕНДЕР: огонь, горящие дома, праздник
sub("r-fire",
"""        // дым
        for (const [meta, ox, oy, px, off] of smokeQueue) {""",
"""        // ---- пожары: пламя, дым и горящие дома ----
        if (sim.col && sim.col.fires && sim.col.fires.length) {
            for (const f of sim.col.fires) {
                if (f.life <= 0) continue;
                const s = worldToScreen(f.x, f.y);
                if (s.x < -140 || s.x > viewW + 140 || s.y < -140 || s.y > viewH + 140) continue;
                const R = Math.max(5, f.r * z);
                const flick = 0.75 + Math.sin(T * 7 + f.born) * 0.25;
                const grd = g.createRadialGradient(s.x, s.y, R * 0.1, s.x, s.y, R * 1.5);
                grd.addColorStop(0, `rgba(255,236,150,${0.95 * flick})`);
                grd.addColorStop(0.35, `rgba(255,140,40,${0.8 * flick})`);
                grd.addColorStop(0.7, `rgba(190,40,20,${0.42 * flick})`);
                grd.addColorStop(1, 'rgba(60,10,0,0)');
                g.fillStyle = grd; g.beginPath(); g.arc(s.x, s.y, R * 1.5, 0, 6.3); g.fill();
                // языки пламени
                for (let i = 0; i < 5; i++) {
                    const a = (i / 5) * 6.2832 + T * 1.6;
                    const px2 = s.x + Math.cos(a) * R * 0.45, py2 = s.y + Math.sin(a) * R * 0.3;
                    const hh = R * (0.5 + Math.abs(Math.sin(T * 6 + i)) * 0.7);
                    g.fillStyle = i % 2 ? `rgba(255,196,72,${0.7 * flick})` : `rgba(255,96,32,${0.65 * flick})`;
                    g.beginPath(); g.moveTo(px2 - R * 0.16, py2); g.quadraticCurveTo(px2, py2 - hh, px2 + R * 0.16, py2); g.closePath(); g.fill();
                }
                // дым струёй
                for (let i = 0; i < 3; i++) {
                    const ph = ((T * 0.5 + i * 0.33) % 1);
                    g.fillStyle = `rgba(90,90,96,${(1 - ph) * 0.28})`;
                    g.beginPath(); g.arc(s.x + Math.sin(T + i) * R * 0.5, s.y - R * (0.6 + ph * 2.6), R * (0.5 + ph * 1.1), 0, 6.3); g.fill();
                }
                if (z > 0.6) drawTag('🔥 горит', s.x, s.y - R * 2.4, 'rgba(90,10,10,0.7)', '#fecaca', '700 9px Inter, sans-serif');
            }
        }
        // горящий дом
        if (gfx.houses && gfx.houses.length) {
            const lvlH = sim.settlement?.stageLevel || 1;
            for (const h of gfx.houses) {
                if (!h.burning || h.minLevel > lvlH) continue;
                const s = worldToScreen(h.x, h.y);
                if (s.x < -120 || s.x > viewW + 120 || s.y < -120 || s.y > viewH + 120) continue;
                const R = Math.max(8, 26 * z);
                for (let i = 0; i < 6; i++) {
                    const a = (i / 6) * 6.2832 + T * 2.1;
                    const px2 = s.x + Math.cos(a) * R * 0.6, py2 = s.y - R * 0.2 + Math.sin(a) * R * 0.24;
                    const hh = R * (0.6 + Math.abs(Math.sin(T * 8 + i * 1.7)) * 0.9);
                    g.fillStyle = i % 2 ? 'rgba(255,190,60,0.8)' : 'rgba(255,88,24,0.75)';
                    g.beginPath(); g.moveTo(px2 - R * 0.2, py2); g.quadraticCurveTo(px2, py2 - hh, px2 + R * 0.2, py2); g.closePath(); g.fill();
                }
                g.fillStyle = 'rgba(70,70,76,0.35)';
                g.beginPath(); g.arc(s.x, s.y - R * 1.8, R * 0.9, 0, 6.3); g.fill();
            }
        }
        // палатка праздника
        if (sim.festival && sim.tickCount < sim.festival.until) {
            const s = worldToScreen(sim.festival.x, sim.festival.y);
            const R = Math.max(10, 20 * z);
            g.save(); g.globalAlpha = 0.9;
            g.fillStyle = '#f472b6'; g.beginPath(); g.moveTo(s.x - R, s.y); g.lineTo(s.x, s.y - R * 1.2); g.lineTo(s.x + R, s.y); g.closePath(); g.fill();
            g.fillStyle = '#fde68a'; g.beginPath(); g.arc(s.x, s.y - R * 1.35, R * 0.22, 0, 6.3); g.fill();
            g.restore();
            if (z > 0.5) drawTag('🎉 праздник', s.x, s.y - R * 1.9, 'rgba(60,10,40,0.6)', '#fbcfe8', '700 9px Inter, sans-serif');
        }
        // дым
        for (const [meta, ox, oy, px, off] of smokeQueue) {""")

# ============================================================ 7. UI: панель общества
sub("r-panel-html",
"""        <div class="rounded-xl bg-slate-900/40 border border-white/10 p-2 flex-1 min-h-[110px] flex flex-col">
            <div class="font-semibold text-purple-300 mb-1">📜 Летопись мира</div>""",
"""        <div class="rounded-xl bg-slate-900/40 border border-white/10 p-2 space-y-1 text-[11px]">
            <div class="flex items-center justify-between">
                <span class="font-semibold text-rose-300">🔥 Самоорганизация общины</span>
                <span id="socAlert" class="text-[10px] text-slate-400"></span>
            </div>
            <div id="socBody" class="text-slate-200 space-y-0.5">Община живёт спокойно.</div>
        </div>
        <div class="rounded-xl bg-slate-900/40 border border-white/10 p-2 flex-1 min-h-[110px] flex flex-col">
            <div class="font-semibold text-purple-300 mb-1">📜 Летопись мира</div>""")

sub("r-panel-update",
"""        try { renderAnimalCard(); } catch (_) {}""",
"""        try { renderAnimalCard(); } catch (_) {}
        try { updateSocPanel(); } catch (_) {}""")

sub("r-panel-fn",
"""    function updateAllUi() {""",
"""    function updateSocPanel() {
        const el = document.getElementById('socBody');
        if (!el) return;
        const C = colInit();
        const fires = (C.fires || []).length;
        const alert = document.getElementById('socAlert');
        if (alert) alert.innerHTML = fires ? `<b class="text-rose-300">🔥 пожар: ${fires}</b>` : (sim.festival && sim.tickCount < sim.festival.until ? '<b class="text-pink-300">🎉 праздник</b>' : '');
        const work = (C.works || [])[0];
        const crew = work ? Object.keys(work.crew || {}).length : 0;
        const fighting = sim.people.filter((p) => p.life && p.life.act === 'firefight').length;
        const rescuers = sim.people.filter((p) => p.life && p.life.act === 'rescue').length;
        const rumor = sim.rumor;
        const trad = (C.traditions || []).map((t) => `${t.name} ×${t.count}`).join(', ');
        el.innerHTML = `
            <div>Пожаров: <b>${C.firesTotal || 0}</b> • потушено <b>${C.doused || 0}</b> • выгорело ${Math.max(0, (C.firesTotal || 0) - (C.doused || 0))}</div>
            ${fires ? `<div class="text-rose-200">🧯 Тушат: <b>${fighting}</b> • спасают: <b>${rescuers}</b> • очагов: ${fires}</div>` : ''}
            ${work ? `<div class="text-amber-200">⛏️ Работы «${work.reason}»: ${work.done}/${work.need} (народу ${crew})</div>` : ''}
            <div>Общих работ выполнено: <b>${C.worksDone || 0}</b> • спасено людей: <b>${C.saved || 0}</b></div>
            <div>Праздников: <b>${C.festivals || 0}</b>${sim.festival && sim.tickCount < sim.festival.until ? ` (сейчас: ${sim.festival.reason})` : ''}</div>
            ${trad ? `<div class="text-emerald-200">📜 Традиции: ${trad}</div>` : ''}
            <div>Слухи: <b>${C.rumors || 0}</b> • из них правдивых <b>${C.rumorsTrue || 0}</b> • опровергнуто <b>${C.denied || 0}</b></div>
            ${rumor ? `<div class="text-slate-300">🗣️ Ходит слух: «${rumor.t}» (верят ${Object.keys(rumor.believes || {}).length})</div>` : ''}
        `;
    }
    function updateAllUi() {""")

# ============================================================ 8. сохранение: новый блок общественной жизни
sub("sv-save",
"""            const payload = JSON.stringify({ sim: JSON.parse(data), eco: ecoSave, v: 2 });""",
"""            const payload = JSON.stringify({ sim: JSON.parse(data), eco: ecoSave, col: { col: sim.col, rumor: sim.rumor, festival: sim.festival, fireSeq: sim.fireSeq, workSeq: sim.workSeq }, v: 4 });""")

sub("sv-load",
"""            const ecoBackup = (parsed && parsed.eco) ? parsed.eco : null;""",
"""            const ecoBackup = (parsed && parsed.eco) ? parsed.eco : null;
            const colBackup = (parsed && parsed.col) ? parsed.col : null;""")

sub("sv-load2",
"""            sim.audioCtx = null;
            sim.drag = { active: false, startX: 0, startY: 0, camX: 0, camY: 0, moved: false };""",
"""            if (colBackup) {
                if (colBackup.col) sim.col = colBackup.col;
                sim.rumor = colBackup.rumor || null;
                sim.festival = colBackup.festival || null;
                if (colBackup.fireSeq) sim.fireSeq = colBackup.fireSeq;
                if (colBackup.workSeq) sim.workSeq = colBackup.workSeq;
                // память жителей: новые поля приходят вместе с человеком, но проверим целостность
                for (const p of sim.people) {
                    if (!Array.isArray(p.workMem)) p.workMem = [];
                    if (!Array.isArray(p.keyMemory)) p.keyMemory = [];
                    if (!Array.isArray(p._forgotten)) p._forgotten = [];
                    if (p.carryWater === undefined) p.carryWater = 0;
                }
            }
            sim.audioCtx = null;
            sim.drag = { active: false, startX: 0, startY: 0, camX: 0, camY: 0, moved: false };""")

io.open(DST, "w", encoding="utf-8").write(s)
print(f"часть 5 (рендер + UI + сохранение): {len(applied)} правок")


# ============================================================ 9. БАЛАНС ОБЩЕСТВЕННЫХ СИСТЕМ
sub("b-fire-risk",
"""    const FIRE = { spreadEvery: 90, spreadChance: 0.22, douseRate: 0.42, radius: 26, smokeEvery: 45 };""",
"""    // Пожар опасен: очаг растёт, жжёт тех, кто рядом, и не всегда его успевают потушить.
    const FIRE = { spreadEvery: 90, spreadChance: 0.22, douseRate: 0.17, radius: 26, smokeEvery: 45, burnHp: 0.35 };""")

sub("b-fire-damage",
"""        for (const f of C.fires) {
            if (f.life <= 0) continue;
            f.growth += 1;""",
"""        for (const f of C.fires) {
            if (f.life <= 0) continue;
            f.growth += 1;
            // огонь жжёт: кто стоит в очаге без воды — получает ожоги (и это видно в HP)
            if (sim.tickCount % 120 === 0) {
                for (const p of sim.people) {
                    if (Math.hypot(p.x - f.x, p.y - f.y) > f.r * 1.3) continue;
                    if ((p.carryWater || 0) > 0) continue;         // с ведром и мокрой тряпкой — не так страшно
                    p.hp = Math.max(1, p.hp - FIRE.burnHp * (1 - (p.skills?.survival || 0) * 0.1));
                    if (Math.random() < 0.25) { psyImpulse(p, 'fear', 20); psyLog(p, 'Обжёгся на пожаре'); }
                }
            }""")

sub("b-heroic",
"""                if (heroes.length >= 3) {
                    C.heroic++;
                    const names = heroes.slice(0, 3).map((id) => (sim.people.find((q) => q.id === id) || {}).name).filter(Boolean);
                    addChronicle(`🧯 Пожар потушен общими силами: ${names.join(', ')} и ещё ${Math.max(0, heroes.length - 3)}.`);""",
"""                if (heroes.length >= 2) {
                    C.heroic++;
                    const names = heroes.slice(0, 3).map((id) => (sim.people.find((q) => q.id === id) || {}).name).filter(Boolean);
                    addChronicle(`🧯 Пожар потушен общими силами: ${names.join(', ')}${heroes.length > 3 ? ' и ещё ' + (heroes.length - 3) : ''}.`);""")

sub("b-brave",
"""        if (Math.random() > brave * fearMul * 0.9) return null;""",
"""        if (Math.random() > brave * fearMul * 1.35) return null;""")

# спасение: реально危 опасные случаи — раненые и те, кто в очаге огня
sub("b-rescue-cond",
"""        let best = null, bd = 1e9;
        for (const q of sim.people) {
            if (q === p || q.hp > 34) continue;
            const d = Math.hypot(q.x - p.x, q.y - p.y);
            if (d < 260 && d < bd) { bd = d; best = q; }
        }
        return best;""",
"""        const C = colInit();
        let best = null, bd = 1e9;
        for (const q of sim.people) {
            if (q === p) continue;
            // в опасности: тяжело ранен, потерял дом или стоит прямо у очага
            const nearFire = (C.fires || []).some((f) => Math.hypot(q.x - f.x, q.y - f.y) < f.r * 2.2);
            if (!(q.hp < 45 || nearFire)) continue;
            const d = Math.hypot(q.x - p.x, q.y - p.y);
            if (d < 320 && d < bd) { bd = d; best = q; }
        }
        return best;""")

sub("b-rescue-effect",
"""                if (q && Math.hypot(q.x - p.x, q.y - p.y) < 60 && q.hp < 60) {
                    q.hp = Math.min(100, q.hp + 8); p.saved = (p.saved || 0) + 1;""",
"""                if (q && Math.hypot(q.x - p.x, q.y - p.y) < 70 && q.hp < 90) {
                    q.hp = Math.min(100, q.hp + 10); p.saved = (p.saved || 0) + 1;
                    // вывели из очага — отводим в сторону
                    if (sim.col && (sim.col.fires || []).some((f) => Math.hypot(q.x - f.x, q.y - f.y) < f.r * 2)) {
                        const home = lifeHomePos(q); q.x = home.x; q.y = home.y;
                    }""")

# труднодостижимые цели: запас еды на зиму и ротация выполненных целей
sub("b-goal-food",
"""        food: (p) => [sim.resources.food, sim.people.length * 8 + 10, 'запас еды в общине'],""",
"""        food: (p) => [sim.resources.food, sim.people.length * 18 + 60, 'запас еды в общине (к зиме)'],""")

sub("b-goal-rotate2",
"""        p.goals = Object.entries(W).sort((a, b) => b[1] - a[1]).slice(0, 3).map(([k, w]) => ({ k, w: Number(w.toFixed(2)) }));
        p.goal = p.goals[0].k;""",
"""        // выполненная цель не висит мёртвым грузом: её вес падает, и человек берётся за следующую
        for (const k in W) {
            const gm = GOAL_METRIC[k];
            if (!gm) continue;
            try { const [cur, tar] = gm(p); if (tar > 0 && cur / tar >= 0.99) W[k] *= 0.3; } catch (_) {}
        }
        p.goals = Object.entries(W).sort((a, b) => b[1] - a[1]).slice(0, 3).map(([k, w]) => ({ k, w: Number(w.toFixed(2)) }));
        p.goal = p.goals[0].k;""")

io.open(DST, "w", encoding="utf-8").write(s)
print(f"часть 6 (баланс): {len(applied)} правок")


# ============================================================ 10. ПРОИЗВОДИТЕЛЬНОСТЬ ПАМЯТИ
# Память не должна стоить дороже самой симуляции: тяжёлые расчёты памяти делаются
# редко (раз в 600 проверок), а в решениях используется уже подготовленный «топ эпизодов».
sub("pf-cache",
"""        person.longTermMemory = keep;
    }""",
"""        person.longTermMemory = keep;
        // Готовим компактный «топ эпизодов» для быстрого влияния на решения:
        // не больше 8 записей, сразу со ссылкой на строку весов действия.
        const top = keep.slice().sort((a, b) => ((b.strength || 1) * (b.importance || 5)) - ((a.strength || 1) * (a.importance || 5))).slice(0, 8);
        person._ltmTop = top.map((m) => {
            const def = memDef(m);
            return {
                h: def.actionHint,
                // знак и вес: сила × значимость, отрицательное событие толкает прочь от действия
                s: (def.weight >= 0 ? 1 : -1) * Math.min(4, m.strength || 1) * Math.max(0.2, clampImportance0To10(m.importance, 5) / 10) / 4,
                im: m.importance, txt: m.text
            };
        });
        person._ltmTopTick = sim.tickCount;
    }
    // Поиск определения события без линейного прохода по 26 записям на каждое воспоминание
    const MEM_DEF = {};
    function memDef(entry) {
        const id = Number(entry && (entry.eventId ?? entry.id));
        if (MEM_DEF[id]) return MEM_DEF[id];
        const def = CAUSAL_EVENTS_26.find((e) => e.id === id) || CAUSAL_EVENTS_26[6];
        MEM_DEF[id] = def;
        return def;
    }""")

sub("pf-use",
"""        if (Array.isArray(person.longTermMemory) && person.longTermMemory.length) {
            let trauma = 0, blessing = 0;
            for (const m of person.longTermMemory) {
                const def = CAUSAL_EVENTS_26.find((e) => e.id === Number(m.eventId ?? m.id)) || CAUSAL_EVENTS_26[6];
                const imp = Math.max(0.2, clampImportance0To10(m.importance, 5) / 10);
                const s = Math.min(4, m.strength || 1);
                const w = (s * imp) / 4;
                const row = ACTION_AFFINITY_MATRIX[def.actionHint] || ACTION_AFFINITY_MATRIX.work;
                for (const a of Object.keys(scores)) scores[a] += (def.weight >= 0 ? 1 : -1) * w * (row[a] || 0) * 0.9;
                if (def.weight < 0) trauma += w; else blessing += w;
            }""",
"""        if (!person._ltmTop && Array.isArray(person.longTermMemory) && person.longTermMemory.length) {
            decayLongTermMemory(person);      // первый раз — построить кэш
        }
        if (Array.isArray(person._ltmTop) && person._ltmTop.length) {
            let trauma = 0, blessing = 0;
            for (const m of person._ltmTop) {
                const row = ACTION_AFFINITY_MATRIX[m.h] || ACTION_AFFINITY_MATRIX.work;
                for (const a in scores) scores[a] += m.s * (row[a] || 0) * 0.9;
                if (m.s < 0) trauma += -m.s; else blessing += m.s;
            }""")

sub("pf-defs",
"""        const existingLong = person.longTermMemory.find((m) => m.signature === signature);""",
"""        const existingLong = person.longTermMemory.find((m) => m.signature === signature);
        person._ltmTopTick = -1;                       // заставить пересобрать кэш""")

io.open(DST, "w", encoding="utf-8").write(s)
print(f"часть 7 (производительность памяти): {len(applied)} правок")


# ============================================================ 11. РЕЖЕ СЧИТАТЬ ВЕСА ДЕЙСТВИЙ
# Полный разбор 26 причин для каждого жителя 1350 раз в сутки — самая дорогая часть
# симуляции. Память добавила к нему вес: считаем реже (раз в 0.4 с вместо 0.17),
# а мгновенные состояния берём из действия жизни, как и раньше.
sub("pf-freq",
"""                if ((sim.tickCount + i) % 10 === 0) {
                    const analysis = computePersonActionWeights(p);""",
"""                L.analysisEvery = 24;
                if ((sim.tickCount + i) % L.analysisEvery === 0) {
                    const analysis = computePersonActionWeights(p);""")

io.open(DST, "w", encoding="utf-8").write(s)
print(f"часть 8 (частота весов): {len(applied)} правок")


# ============================================================ 12. КНОПКА «ПРАЗДНИК» — ЧЕРЕЗ ОБЩУЮ СИСТЕМУ
sub("b-festival-btn",
"""        document.getElementById('actFestival')?.addEventListener('click', () => {
            for (const p of sim.people) {
                p.morale = Math.min(100, p.morale + 10);
                recordPersonCausalEvent(p, 19, 'Общий праздник у костра', 'Община', 5.2);
            }
            addChronicle('🔥 В поселении прошёл большой праздник у костра!');
            playSoftSound('event');
            updateAllUi();
        });""",
"""        document.getElementById('actFestival')?.addEventListener('click', () => {
            // Праздник, устроенный вручную, идёт через ту же систему, что и стихийный:
            // сцена, участники, память, традиция и счётчики — а не просто «+10 настроения».
            const C = colInit();
            C.lastFestival = 0;
            const st = lifeBuilding('hall');
            sim.festival = { reason: 'праздник у костра', until: sim.tickCount + DAY_TICKS * 0.7, x: st.x, y: st.y + 20 };
            C.festivals++;
            C.lastFestival = sim.tickCount;
            const same = C.traditions.find((t) => t.name === 'праздник у костра');
            if (same) { same.count++; same.strength = Math.min(5, same.strength + 0.5); } else C.traditions.push({ name: 'праздник у костра', count: 1, strength: 1, since: sim.year });
            for (const p of sim.people) {
                p.morale = Math.min(100, p.morale + 10);
                psyImpulse(p, 'joy', 14); psyImpulse(p, 'lonely', -18);
                memFocus(p, 'Праздник у костра', 0.8);
                recordPersonCausalEvent(p, 19, 'Общий праздник у костра', 'Община', 5.4);
            }
            addChronicle('🎉 В поселении прошёл большой праздник у костра!');
            playSoftSound('event');
            updateAllUi();
        });""")

io.open(DST, "w", encoding="utf-8").write(s)
print(f"часть 9 (кнопка праздника): {len(applied)} правок")


# ============================================================ 13. ЦЕЛИ НЕ СХЛОПЫВАЮТСЯ В ОДНУ
# Найдено прогоном: к 7 году у всех жителей одна и та же цель «пища». Причина — голодный
# вес цели и бонус за скудость перебивали всё остальное. Теперь: скудость считается по
# настоящему дефициту, выполненная цель почти выключается, а безнадёжная — отбрасывается.
sub("g-antidom",
"""        const W = {
            food: 0.35 + p.hunger / 130 + (scarce ? 0.5 : 0) + T.diligence * 0.1,""",
"""        const reallyScarce = sim.resources.food < pop * 4;      // настоящий дефицит, а не «запас меньше нормы»
        const W = {
            food: 0.35 + p.hunger / 260 + (reallyScarce ? 0.55 : 0) + T.diligence * 0.1,""")

sub("g-giveup",
"""        // выполненная цель не висит мёртвым грузом: её вес падает, и человек берётся за следующую
        for (const k in W) {
            const gm = GOAL_METRIC[k];
            if (!gm) continue;
            try { const [cur, tar] = gm(p); if (tar > 0 && cur / tar >= 0.99) W[k] *= 0.3; } catch (_) {}
        }""",
"""        // выполненная цель не висит мёртвым грузом: её вес падает, и человек берётся за следующую.
        // Застрявшая цель (держится давно, а прогресса нет) — тоже: люди меняют планы.
        if (!p.goalTrack) p.goalTrack = {};
        for (const k in W) {
            const gm = GOAL_METRIC[k];
            if (!gm) continue;
            try {
                const [cur, tar] = gm(p);
                const pct = tar > 0 ? cur / tar : 0;
                if (pct >= 0.99) W[k] *= 0.12;
                else if (pct < 0.12) {
                    const tr = p.goalTrack[k] || (p.goalTrack[k] = { since: sim.tickCount, tries: 0 });
                    tr.tries = (sim.tickCount - tr.since) / (DAY_TICKS * 6);
                    if (tr.tries > 2) W[k] *= 0.45;          // полтора десятка суток без сдвига — меняем курс
                } else p.goalTrack[k] = { since: sim.tickCount, tries: 0 };
            } catch (_) {}
        }""")

io.open(DST, "w", encoding="utf-8").write(s)
print(f"часть 10 (разнообразие целей): {len(applied)} правок")


# ============================================================ 14. ПОЖАР ДОЛЖЕН ДОХОДИТЬ ДО ПОСЁЛКА
# Проверка на 10 годах показала: поджог домов не срабатывал ни разу (0) — очаги всегда
# возникали в глубине леса. Теперь часть возгораний — у самого посёлка, и огонь реально
# переходит на жильё, а пострадавшая семья остаётся без крова (и это видно в статистике).
sub("b-fire-near-settlement",
"""        let x = opts.x, y = opts.y;
        if (x === undefined) {
            const trees = (gfx.trees || []).filter((t) => !t.hide && t.type !== 'rock');
            if (!trees.length) return null;
            const t = trees[(Math.random() * trees.length) | 0];
            x = t.x; y = t.y;
        }""",
"""        let x = opts.x, y = opts.y;
        if (x === undefined) {
            // Четыре возгорания из десяти — рядом с жильём (костёр, искра, сухая трава у дома):
            // иначе огонь горит только в чаще и никогда не угрожает людям.
            const nearHouse = Math.random() < 0.4;
            if (nearHouse) {
                const hs = (gfx.houses || []).filter((h) => h.minLevel <= (sim.settlement?.stageLevel || 1));
                if (hs.length) {
                    const h = hs[(Math.random() * hs.length) | 0];
                    x = h.x + (Math.random() - 0.5) * 90; y = h.y + (Math.random() - 0.5) * 70;
                    opts.cause = opts.cause || 'непотушенный костёр у дома';
                }
            }
            if (x === undefined) {
                const trees = (gfx.trees || []).filter((t) => !t.hide && t.type !== 'rock');
                if (!trees.length) return null;
                const t = trees[(Math.random() * trees.length) | 0];
                x = t.x; y = t.y;
            }
        }""")

sub("b-fire-house-chance",
"""            if (Math.random() < 0.12) {
                const h = (gfx.houses || []).find((hh) => hh.minLevel <= (sim.settlement?.stageLevel || 3) && Math.hypot(hh.x - f.x, hh.y - f.y) < 240);""",
"""            if (Math.random() < 0.3) {
                const h = (gfx.houses || []).find((hh) => hh.minLevel <= (sim.settlement?.stageLevel || 1) && Math.hypot(hh.x - f.x, hh.y - f.y) < 300);""")

# дом тушат: пока он горит, пожарные бьют по нему, а не только по очагу
sub("b-house-douse",
"""            case 'firefight': {
                const C = colInit();
                const f = C.fires[0];
                if (!f) { L.t = 1; break; }""",
"""            case 'firefight': {
                const C = colInit();
                const f = C.fires[0];
                if (!f) { L.t = 1; break; }
                // если ближе горит дом — тушим дом
                const hb = colBurningHouse();
                if (hb && Math.hypot(hb.x - p.x, hb.y - p.y) < 50) {
                    hb.burnT = Math.max(0, (hb.burnT || 0) - 220);
                    if ((p.carryWater || 0) > 0) { p.carryWater -= 1; hb.burnT = Math.max(0, hb.burnT - 260); }
                    p.firefights = (p.firefights || 0) + 1;
                    if (hb.burnT <= 0) { hb.burning = 0; addChronicle(`🏠 Дом отстояли — ${p.name} и соседи потушили огонь.`); }
                    L.t = 30; break;
                }""")

io.open(DST, "w", encoding="utf-8").write(s)
print(f"часть 11 (пожар у жилья): {len(applied)} правок")


# ============================================================ 15. СОХРАНЕНИЕ: циклические ссылки у зверей
# Найдено прогоном QA: сохранение падало с «Converting circular structure to JSON».
# У хищника есть живые ссылки на добычу, тушу и защитника стада (a.prey, a.carcass,
# a.defendPred) — это граф объектов, который JSON не переживает. Эти поля вычисляются
# заново в первом же тике, поэтому в сохранение они не попадают.
sub("sv-circular",
"""            const ecoSave = {
                wild: (gfx.wild || []).filter((a) => !a.gone),""",
"""            const ecoSave = {
                // живые ссылки на других зверей вырезаем: они восстанавливаются в симуляции
                wild: (gfx.wild || []).filter((a) => !a.gone).map((a) => {
                    const copy = {};
                    for (const k in a) {
                        if (k === 'prey' || k === 'carcass' || k === 'defendPred' || k === 'target') continue;
                        copy[k] = a[k];
                    }
                    return copy;
                }),""")

io.open(DST, "w", encoding="utf-8").write(s)
print(f"часть 12 (сохранение без циклов): {len(applied)} правок")
