    // =========================================================================
    // 5z. ФРАКЦИИ, ПАРТИИ, ГРУППЫ, КЛАНЫ
    // =========================================================================
    // До этого у жителя было поле p.faction, но оно проставлялось по чётности
    // индекса в момент объявления войны — то есть «фракция» была меткой для
    // боя, а не сообществом. Здесь фракции появляются сами: по общим чертам
    // характера, общему делу и соседству. У каждой есть лидер, казна, идея,
    // отношения с другими и память об обидах.
    //
    // Клан отличается от партии не названием, а правилом вступления: в клан
    // входят по родству, в партию — по убеждениям, в группу — по делу.

    const FACTION_KINDS = {
        clan:    { icon: '🩸', label: 'клан',    word: 'клан',    join: 'по крови' },
        party:   { icon: '🚩', label: 'партия',  word: 'партия',  join: 'по убеждениям' },
        group:   { icon: '🤝', label: 'группа',  word: 'группа',  join: 'по делу' },
        faction: { icon: '⚔️', label: 'фракция', word: 'фракция', join: 'по интересам' }
    };

    // Идеи фракций: к чему они стремятся. Идея задаёт, какие действия общины
    // фракция одобряет, а какие порицает — от этого зависит её вес в летописи.
    const FACTION_IDEAS = {
        order:   { name: 'Порядок',   icon: '🛡️', like: ['court', 'patrol', 'law'],      dislike: ['crime', 'riot'] },
        freedom: { name: 'Свобода',   icon: '🕊️', like: ['trade', 'craft', 'festival'], dislike: ['war', 'tax'] },
        labor:   { name: 'Труд',      icon: '⛏️', like: ['work', 'farm', 'build'],       dislike: ['idle', 'crime'] },
        faith:   { name: 'Вера',      icon: '🕯️', like: ['festival', 'tradition'],       dislike: ['crime', 'war'] },
        progress:{ name: 'Прогресс',  icon: '🔬', like: ['science', 'build', 'trade'],   dislike: ['tradition'] },
        blood:   { name: 'Родня',     icon: '🔥', like: ['family', 'festival'],          dislike: ['war'] }
    };

    // Палитра фракций: цвет нашивки в 3D и цвет в панели.
    const FACTION_PALETTE = ['#4a8fe0', '#e04a4a', '#3fbf7f', '#d9a441', '#a855f7', '#22b8cf', '#f06292', '#8d6e63'];

    function facInit() {
        if (!sim.factions) sim.factions = [];
        if (!sim._facNextId) sim._facNextId = 1;
        if (!sim._facNextBadge) sim._facNextBadge = 1;
        if (sim.factionLog === undefined) sim.factionLog = [];
    }

    function facKindOf(f) { return FACTION_KINDS[f.kind] || FACTION_KINDS.group; }

    function facMembers(f) {
        if (!f || !Array.isArray(f.memberIds)) return [];
        return f.memberIds.map((id) => sim.people.find((p) => p.id === id)).filter(Boolean);
    }

    // Вес фракции = люди × их влияние. Лидер весит больше, ребёнок — меньше.
    function facWeight(f) {
        let w = 0;
        for (const p of facMembers(f)) {
            w += 1 + ((p.rep || 0) * 0.5) + (p.id === f.leaderId ? 2 : 0);
        }
        return Number(w.toFixed(1));
    }

    // Общая черта — среднее по членам. По ней фракции и сравниваются.
    function facTrait(f, key) {
        const ms = facMembers(f);
        if (!ms.length) return 0.5;
        let s = 0;
        for (const p of ms) s += (p.tr && p.tr[key]) || 0.5;
        return s / ms.length;
    }

    function facCreate(kind, opts = {}) {
        facInit();
        const ideaKeys = Object.keys(FACTION_IDEAS);
        const ideaKey = opts.idea && FACTION_IDEAS[opts.idea] ? opts.idea
            : ideaKeys[Math.floor(Math.random() * ideaKeys.length)];
        const color = FACTION_PALETTE[(sim._facNextBadge++ - 1) % FACTION_PALETTE.length];
        const f = {
            id: 'F' + (sim._facNextId++),
            name: opts.name || facName(kind, ideaKey),
            kind,
            idea: ideaKey,
            color,
            memberIds: [],
            leaderId: null,
            mood: 55,              // довольство фракции положением в общине
            loyalty: 60,           // насколько члены держатся вместе
            wealth: 0,
            formed: sim.year,
            formedTick: sim.tickCount,
            history: []
        };
        sim.factions.push(f);
        if (opts.members) for (const p of opts.members) facJoin(f, p, true);
        facElectLeader(f);
        facLog(f, `Основана ${facKindOf(f).label} «${f.name}»`);
        return f;
    }

    function facName(kind, ideaKey) {
        const idea = FACTION_IDEAS[ideaKey] || FACTION_IDEAS.order;
        const base = {
            clan: ['Род', 'Дом', 'Семья'],
            party: ['Партия', 'Союз', 'Лига'],
            group: ['Артель', 'Круг', 'Товарищество'],
            faction: ['Фракция', 'Блок', 'Движение']
        }[kind] || ['Круг'];
        const suffix = ['Севера', 'Юга', 'Очага', 'Реки', 'Камня', 'Костров', 'Ветвей', 'Тишины'];
        // имена должны различаться: иначе в панели две «Фракции «Прогресс Ветвей»»
        // с разными людьми, и непонятно, кто есть кто
        for (let tries = 0; tries < 40; tries++) {
            const word = base[Math.floor(Math.random() * base.length)];
            const s = suffix[Math.floor(Math.random() * suffix.length)];
            const name = `${word} «${idea.name} ${s}»`;
            if (!(sim.factions || []).some((x) => x.name === name)) return name;
        }
        return `${base[0]} «${idea.name} ${sim._facNextId}»`;
    }

    function facLog(f, text) {
        if (!f) return;
        if (!Array.isArray(f.history)) f.history = [];
        f.history.unshift({ y: sim.year, text });
        if (f.history.length > 12) f.history.pop();
        if (sim.factionLog) {
            sim.factionLog.unshift({ y: sim.year, t: text, f: f.id });
            if (sim.factionLog.length > 40) sim.factionLog.pop();
        }
    }

    // Вступление: у человека одна фракция. Клан важнее партии — кровь не
    // переписывается, поэтому клановая принадлежность не перебивается партией.
    function facJoin(f, p, silent) {
        if (!f || !p) return false;
        facInit();
        if (p.factionId) {
            const old = sim.factions.find((x) => x.id === p.factionId);
            if (old && old.kind === 'clan' && f.kind !== 'clan') return false;
            if (old) facLeave(old, p, true);
        }
        if (!f.memberIds.includes(p.id)) f.memberIds.push(p.id);
        p.factionId = f.id;
        p.faction = f.name;
        if (!silent) {
            psyImpulse(p, 'joy', 4);
            psyImpulse(p, 'attach', 6);
        }
        return true;
    }

    function facLeave(f, p, silent) {
        if (!f || !p) return;
        f.memberIds = (f.memberIds || []).filter((id) => id !== p.id);
        if (p.factionId === f.id) { p.factionId = null; p.faction = null; }
        if (!silent) {
            psyImpulse(p, 'sad', 6);
            psyImpulse(p, 'resent', 5);
        }
        if (f.leaderId === p.id) facElectLeader(f);
    }

    // Лидер — самый влиятельный и общительный взрослый. Если лидер ушёл из
    // мира (умер), фракция не должна остаться без головы.
    function facElectLeader(f) {
        if (!f) return null;
        const ms = facMembers(f).filter((p) => isAdult(p));
        if (!ms.length) { f.leaderId = null; return null; }
        const score = (p) => (p.rep || 0) * 2 + ((p.tr && p.tr.leadership) || 0.5) * 6
            + ((p.tr && p.tr.sociability) || 0.5) * 3 + (p.id === f.leaderId ? 1.2 : 0);
        ms.sort((a, b) => score(b) - score(a));
        const prev = f.leaderId;
        f.leaderId = ms[0].id;
        if (prev && prev !== f.leaderId) facLog(f, `Новый лидер — ${ms[0].name}`);
        return ms[0];
    }

    // Родство для клана: кровь (родитель-ребёнок) или брак. Двое женатых без
    // взрослых детей клана не образуют — нужен третий.
    function facKinship(a, b) {
        if (!a || !b) return false;
        if (isRelative(a, b)) return true;
        return !!((a.partnerId && a.partnerId === b.id) || (b.partnerId && b.partnerId === a.id));
    }

    // Совместимость человека с фракцией: общие черты (партия) или родство (клан)
    // или общее дело (группа).
    function facAffinity(f, p) {
        if (!f || !p || !p.tr) return 0;
        if (f.kind === 'clan') {
            const kin = f.memberIds.some((id) => {
                const q = sim.people.find((x) => x.id === id);
                return q && facKinship(p, q);
            });
            return kin ? 1 : 0;
        }
        let d = 0;
        const keys = f.kind === 'party'
            ? ['honesty', 'ambition', 'sociability', 'courage', 'discipline']
            : ['diligence', 'sociability', 'empathy', 'curiosity'];
        for (const k of keys) d += 1 - Math.abs(((p.tr[k] ?? 0.5)) - facTrait(f, k));
        let a = d / keys.length;
        if (f.kind === 'group') {
            if (p.role === (f.role || '')) a += 0.25;      // артель по ремеслу
            if (p.factionId) a -= 0.15;
        } else if (p.factionId) a -= 0.3;
        return Number(a.toFixed(3));
    }

    // ---- рождение фракций ----
    // Правила намеренно простые и проверяемые: не появится фракция из одного
    // человека, не появится вторая фракция того же рода с тем же лидером.
    function facTryForm() {
        facInit();
        const adults = sim.people.filter((p) => isAdult(p) && p.tr);
        if (adults.length < 4) return null;
        const free = adults.filter((p) => !p.factionId);
        if (free.length < 3) return null;

        // 1) клан: если в общине есть родня, но клана у неё ещё нет.
        // Клан — это не пара: нужен третий взрослый, связанный кровью или браком.
        // Иначе каждый женатый двор стал бы «кланом», и посёлок распался бы на пары.
        for (const p of free) {
            const kin = sim.people.filter((q) => q !== p && isAdult(q) && !q.factionId && facKinship(p, q));
            if (kin.length >= 2) {
                const f = facCreate('clan', { members: [p, ...kin.slice(0, 4)], idea: 'blood' });
                facChron(f, `${facKindOf(f).icon} Сложился ${facKindOf(f).word} «${f.name}» — ${f.memberIds.length} родичей.`);
                return f;
            }
        }
        // 2) партия: из недовольных или из тех, кто высоко ценит порядок
        if (!sim.factions.some((f) => f.kind === 'party') && free.length >= 4) {
            if (sim.corruption > 22 || sim.crimeIndex > 18 || Math.random() < 0.5) {
                const f = facCreate('party', { idea: 'order', members: free.slice(0, Math.max(3, Math.round(free.length * 0.4))) });
                facChron(f, `${facKindOf(f).icon} Образовалась ${facKindOf(f).word} «${f.name}» — требуют порядка (коррупция ${Math.round(sim.corruption)}%).`);
                return f;
            }
        }
        // 3) группа/артель: по общему делу и ремеслу
        if (!sim.factions.some((f) => f.kind === 'group') && free.length >= 3) {
            const role = free[0].role;
            const same = free.filter((p) => p.role === role).slice(0, 4);
            if (same.length >= 2) {
                const f = facCreate('group', { idea: 'labor', members: same });
                f.role = role;
                facChron(f, `${facKindOf(f).icon} Сбилась ${facKindOf(f).word} «${f.name}» — ${role.toLowerCase()} держатся вместе.`);
                return f;
            }
        }
        // 4) фракция по интересам: когда кровной родни ещё нет (дети не выросли),
        // а партия и артель уже сложились, община всё равно делится — по склонности.
        // Без этого шага посёлок замирал: новых фракций не появлялось годами.
        if (free.length >= 3) {
            const axes = [
                { key: 'courage', idea: 'order', name: 'Охранный' },
                { key: 'curiosity', idea: 'progress', name: 'Искательский' },
                { key: 'empathy', idea: 'faith', name: 'Милосердный' },
                { key: 'ambition', idea: 'freedom', name: 'Вольный' }
            ].sort((a, b) => {
                const avg = (x) => free.reduce((s, p) => s + ((p.tr[x.key] ?? 0.5)), 0) / free.length;
                return avg(b) - avg(a);
            });
            const ax = axes[0];
            const crew = free.filter((p) => (p.tr[ax.key] ?? 0.5) > 0.48).slice(0, 5);
            if (crew.length >= 3) {
                const f = facCreate('faction', { members: crew, idea: ax.idea });
                f.axis = ax.key;
                facChron(f, `${facKindOf(f).icon} Сложилась ${facKindOf(f).word} «${f.name}» — ${ax.name.toLowerCase()} нрав объединил ${crew.length} чел.`);
                return f;
            }
        }
        return null;
    }

    // Фракция говорит в летописи не чаще раза в сезон — иначе лента тонет.
    function facChron(f, text) {
        if (!f) return;
        if (sim.tickCount - (f._lastChron || -1e9) < SEASON_TICKS) return;
        f._lastChron = sim.tickCount;
        addChronicle(text);
    }

    // ---- раскол и роспуск ----
    // Фракция распадается, если в ней осталось меньше двух взрослых или
    // лояльность провалилась: тогда часть уходит в новую фракцию.
    function facSplit(f) {
        if (!f) return null;
        const ms = facMembers(f);
        if (ms.length < 4) return null;
        // Уходим те, кому меньше всего по пути с остальными. Раньше порог был
        // фиксированным (совместимость < 0.45), и сплочённая большая фракция
        // при плохом настроении распадалась целиком вместо того, чтобы
        // разделиться. Теперь откалывается самая слабая треть.
        const scored = ms.map((p) => [p, facAffinity(f, p)]).sort((a, b) => a[1] - b[1]);
        const take = Math.max(2, Math.floor(ms.length / 3));
        const half = scored.slice(0, take).map((x) => x[0]);
        if (half.length < 2) return null;
        for (const p of half) facLeave(f, p, true);
        const child = facCreate(f.kind === 'clan' ? 'group' : f.kind, {
            members: half,
            idea: f.idea === 'order' ? 'freedom' : 'order'
        });
        child.parentId = f.id;
        f.loyalty = Math.max(20, f.loyalty - 15);
        facChron(f, `💥 Раскол: от «${f.name}» отделились ${half.length} и создали «${child.name}».`);
        for (const p of half) {
            psyImpulse(p, 'anger', 10);
            recordPersonCausalEvent(p, 8, `Раскол во фракции «${f.name}»`, f.name, 6.0);
        }
        return child;
    }

    function facDisband(f, reason) {
        if (!f) return;
        // чистим ссылки у всех, кто считает себя членом: держать их только в
        // memberIds нельзя — список мог разойтись с полем человека
        for (const p of sim.people) {
            if (p.factionId !== f.id) continue;
            p.factionId = null; p.faction = null;
            if (reason) psyImpulse(p, 'sad', 8);
        }
        for (const p of facMembers(f)) {
            p.factionId = null; p.faction = null;
            if (reason) psyImpulse(p, 'sad', 8);
        }
        f.memberIds = [];
        f.leaderId = null;
        f.disbanded = sim.year;
        f.disbandReason = reason || '';
        sim.factions = sim.factions.filter((x) => x !== f);
        if (sim.factionLog) sim.factionLog.unshift({ y: sim.year, t: `Распущена «${f.name}»${reason ? ': ' + reason : ''}`, f: null });
    }

    // ---- сердце системы: шаг фракционной жизни ----
    // Вызывается из runTicks раз в ~120 тиков. Каждый шаг фракции «живут»:
    // казна, довольство, вербовка, смена лидера, расколы.
    function facTick() {
        facInit();
        // убираем мёртвых
        const alive = new Set(sim.people.map((p) => p.id));
        for (const f of sim.factions) {
            const before = (f.memberIds || []).length;
            f.memberIds = (f.memberIds || []).filter((id) => alive.has(id));
            // вожак мог умереть, не выходя из списка, или уйти — фракция не может
            // остаться безголовой: выбираем нового из живых членов
            if (f.leaderId && !alive.has(f.leaderId)) facElectLeader(f);
            else if (!f.leaderId && f.memberIds.length) facElectLeader(f);
            if (f.memberIds.length !== before && f.leaderId && !alive.has(f.leaderId)) facElectLeader(f);
        }

        for (const f of sim.factions.slice()) {
            const ms = facMembers(f);
            if (!ms.length) { facDisband(f, 'не осталось членов'); continue; }

            // казна: взносы по достатку, траты на поддержку бедных
            let dues = 0, spent = 0;
            for (const p of ms) {
                const pay = Math.min(1.2, (p.wealth || 0) * 0.02);
                p.wealth = Math.max(0, (p.wealth || 0) - pay);
                dues += pay;
            }
            const poor = ms.filter((p) => (p.wealth || 0) < 4);
            for (const p of poor) {
                const gift = Math.min(2, f.wealth * 0.15);
                p.wealth = (p.wealth || 0) + gift; spent += gift;
            }
            f.wealth = Math.max(0, f.wealth + dues - spent);

            // довольство фракции: сытость и безопасность её людей против
            // положения в общине (коррупция и преступность бьют по всем)
            const avgMorale = ms.reduce((a, p) => a + (p.morale || 50), 0) / ms.length;
            const gripes = (sim.corruption || 0) * 0.25 + (sim.crimeIndex || 0) * 0.2;
            const ideaFit = FACTION_IDEAS[f.idea] ? 1 : 0;
            f.mood = clamp100(f.mood + (avgMorale - gripes - f.mood) * 0.25 + ideaFit * 0.2);
            f.loyalty = clamp100(f.loyalty + (ms.length > 2 ? 0.4 : -1.2));

            // вербовка: свободные взрослые с высокой совместимостью
            const recruits = sim.people
                .filter((p) => !p.factionId && isAdult(p) && p.tr && facAffinity(f, p) > 0.55)
                .slice(0, 2);
            for (const p of recruits) {
                if (Math.random() < 0.35) {
                    facJoin(f, p);
                    recordPersonCausalEvent(p, 19, `Вступил(а) в «${f.name}»`, f.name, 5.5);
                    psyLog(p, `Вступил(а) в ${facKindOf(f).word} «${f.name}»`);
                }
            }

            // лидер меняется, если потерял вес
            const leader = sim.people.find((p) => p.id === f.leaderId);
            if (!leader || !isAdult(leader) || (leader.rep || 0) < 0.5) facElectLeader(f);

            // расколы и распад
            if (f.mood < 28 && ms.length >= 5 && Math.random() < 0.25) {
                facSplit(f);
            } else if ((f.mood < 12 && ms.length <= 2) || f.loyalty < 15) {
                facDisband(f, f.mood < 12 ? 'люди разошлись' : 'потеряли веру');
                addChronicle(`🚪 ${facKindOf(f).icon} ${facKindOf(f).label} «${f.name}» распалась.`);
            }

            // деньги и влияние: членство влияет на уважение в общине
            for (const p of ms) {
                if (p.id === f.leaderId) p.rep = Math.min(12, (p.rep || 0) + 0.01);
            }
        }

        // новые фракции появляются, пока община растёт
        const maxFacs = 1 + Math.floor(sim.people.length / 9) + Math.min(2, Math.floor(sim.year / 12));
        if (sim.factions.length < maxFacs && Math.random() < 0.5) facTryForm();

        // после мира снимаем ярлык «Нейтралы» с тех, у кого нет фракции —
        // иначе он висит в карточке жителя годами
        for (const p of sim.people) {
            if (!p.factionId && p.faction === 'Нейтралы' && !sim.war?.active) p.faction = null;
        }
        // синхронизируем старый p.faction (по нему красятся нашивки и война)
        for (const p of sim.people) {
            if (p.factionId) {
                const f = sim.factions.find((x) => x.id === p.factionId);
                p.faction = f ? f.name : null;
            }
        }
        for (const f of sim.factions) {
            const before = (f.memberIds || []).length;
            f._weight = facWeight(f);
            if (before !== f._weightPrev) f._weightPrev = before;
        }
    }

    // ---- война по фракциям ----
    // Раньше toggleWarState делил людей по чётности индекса. Теперь, если
    // фракции есть, воюют именно они: две самые крупные, остальные — нейтралы.
    function facWarSides() {
        facInit();
        const live = sim.factions.filter((f) => f.memberIds.length >= 2)
            .sort((a, b) => facWeight(b) - facWeight(a));
        if (live.length < 2) return null;
        return [live[0], live[1]];
    }

    function facAssignWar() {
        const sides = facWarSides();
        if (!sides) return false;
        const [a, b] = sides;
        for (const p of sim.people) {
            if (a.memberIds.includes(p.id)) p.faction = a.name;
            else if (b.memberIds.includes(p.id)) p.faction = b.name;
            // члены третьих фракций не воюют и НЕ теряют своё имя: иначе их
            // нашивка становилась серой, а в карточке писалось «Нейтралы»
            else if (!p.factionId) p.faction = 'Нейтралы';
        }
        sim.war.factions = [a.name, b.name];
        return true;
    }

    // Цвет нашивки для 3D: сначала фракция, иначе старый военный цвет.
    // Прокрутить время для тестов и отладки: runTicks уважает паузу, поэтому
    // на время прокрутки её снимаем, шагаем и возвращаем как было.
    function facAdvance(ticks) {
        const was = sim.paused;
        sim.paused = false;
        try {
            const chunk = 2000;
            for (let left = ticks; left > 0; left -= chunk) runTicks(Math.min(chunk, left));
        } finally {
            sim.paused = was;
        }
    }

    function facColorOf(p) {
        if (p && p.factionId && sim.factions) {
            const f = sim.factions.find((x) => x.id === p.factionId);
            if (f) return f.color;
        }
        return null;
    }

