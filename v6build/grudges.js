    // ---- Сеть взаимных обид ---------------------------------------------
    // Раньше обида была одна на человека (p.emo.resent — «обида на мир») и
    // пара отношений. Мир не знал, что обида переходит по близким: если
    // обидели отца, сын невзлюбит обидчика, хотя тот его не трогал.
    // Теперь у каждого есть список личных обид, и они расползаются по кругу
    // родни и друзей с затуханием — так складывается сеть, а не точки.

    const GRUDGE_KIN_SPREAD = 0.55;   // родне достаётся больше половины обиды
    const GRUDGE_FRIEND_SPREAD = 0.3;

    // Имена и причины приходят из мира (и из тестов): в HTML их нельзя класть
    // как есть, иначе кавычка в имени ломает карточку.
    function grEsc(v) {
        return String(v === undefined || v === null ? '' : v)
            .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
    }

    function grudgeInit(p) {
        if (!p) return;
        if (!Array.isArray(p.grudges)) p.grudges = [];
    }

    // Личная обида: копится, не складывается больше 100, помнит, за что.
    function grudgeAdd(p, byId, byName, reason, weight) {
        if (!p || !byId || p.id === byId || weight <= 0) return null;
        grudgeInit(p);
        let g = p.grudges.find((x) => x.by === byId);
        if (!g) { g = { by: byId, byName: byName || '?', w: 0, n: 0, reason: reason || '', since: sim.tickCount }; p.grudges.push(g); }
        g.w = Math.min(100, g.w + weight);
        g.n += 1;
        g.reason = reason || g.reason;
        g.at = sim.tickCount;
        if (p.grudges.length > 8) {
            p.grudges.sort((a, b) => b.w - a.w);
            p.grudges.length = 8;
        }
        return g;
    }

    // Обида переходит к близким обиженного. Тот, кто не был ни при чём,
    // всё равно начинает коситься на обидчика — это и делает сеть.
    function grudgeSpread(victim, byId, byName, reason, weight) {
        if (!victim || !byId) return [];
        const touched = [];
        for (const q of sim.people) {
            if (!q || q.id === byId || q.id === victim.id || q.hp <= 0) continue;
            const rel = relGet(q, victim.id, false);
            const kin = isRelative(q, victim);
            const friend = rel && rel.a > 30;
            if (!kin && !friend) continue;
            const k = kin ? GRUDGE_KIN_SPREAD : GRUDGE_FRIEND_SPREAD;
            const g = grudgeAdd(q, byId, byName, `${reason} (за ${victim.name})`, weight * k);
            if (g) touched.push({ id: q.id, name: q.name, w: Math.round(g.w), kin });
        }
        return touched;
    }

    // Кто держит обиду на этого человека и насколько — одним числом.
    function grudgeAgainst(id) {
        let total = 0, holders = 0, worst = null;
        for (const p of sim.people) {
            if (!p || p.hp <= 0 || !Array.isArray(p.grudges)) continue;
            for (const g of p.grudges) {
                if (g.by !== id) continue;
                total += g.w; holders++;
                if (!worst || g.w > worst.w) worst = { name: p.name, w: g.w, reason: g.reason, id: p.id };
            }
        }
        return { total: Math.round(total), holders, worst };
    }

    // Обиды живут и гаснут: без новых поводов человек отходит.
    // Раз в сутки, чтобы не жечь CPU.
    function grudgeTick() {
        // Сколько полных суток прошло с прошлого раза. Раньше вычиталась
        // «одна девяностая» (100 / (день*9) = 0.0025) — обида не гасла никогда.
        const today = Math.floor(sim.tickCount / DAY_TICKS);
        const dDays = Math.max(0, today - (sim._grudgeDaySeen || 0));
        sim._grudgeDaySeen = today;
        const step = dDays > 0 ? Math.min(3, dDays) : 1;    // ручной вызов = один день
        for (const p of sim.people) {
            if (!p || p.hp <= 0 || !Array.isArray(p.grudges) || !p.grudges.length) continue;
            const num = p.grudges.length;
            for (const g of p.grudges) {
                g.w -= step * (100 / 9);                         // полная обида — за 9 дней
                // Если обидчик умер, обида становится «памятью»: остывает быстрее
                const alive = sim.people.some((q) => q.id === g.by && q.hp > 0);
                if (!alive) g.w -= step * (100 / 3);
            }
            p.grudges = p.grudges.filter((x) => x.w > 2);
            if (p.grudges.length !== num) {
                // сильная обида меняет и общее настроение — это не отдельная
                // переменная, а след сети: чем больше вокруг обид, тем хуже всем
                const worst = p.grudges.slice().sort((a, b) => b.w - a.w)[0];
                if (!worst) psyImpulse(p, 'resent', -8);
            }
        }
    }

    // Обида на мир считается из сети, а не живёт сама по себе.
    // Вызывается там, где раньше читали p.emo.resent как самостоятельную величину.
    function grudgeResent(p) {
        if (!p || !Array.isArray(p.grudges) || !p.grudges.length) return (p.emo && p.emo.resent) || 0;
        let s = 0;
        for (const g of p.grudges) s += g.w;
        return Math.min(100, s * 0.8 + ((p.emo && p.emo.resent) || 0) * 0.3);
    }

    // Ссора и примирение теперь оставляют след в сети: примирение гасит
    // обиды обеих сторон и близких, иначе «сеть» только росла бы.
    function grudgeForgive(p, q) {
        if (!p || !q) return 0;
        let n = 0;
        for (const a of [p, q]) {
            if (Array.isArray(a.grudges)) a.grudges = a.grudges.filter((g) => {
                if (g.by === (a === p ? q.id : p.id)) { n++; return false; }
                return true;
            });
        }
        // близкие тоже отходят
        for (const r of sim.people) {
            if (!r || !Array.isArray(r.grudges)) continue;
            if (!isRelative(r, p) && !isRelative(r, q)) continue;
            for (const g of r.grudges) {
                if (g.by === p.id || g.by === q.id) g.w *= 0.6;
            }
        }
        return n;
    }

    // Карточка: с кем в ссоре и почему — видно, откуда взялась вражда.
    function grudgeCardHtml(p) {
        if (!p || !Array.isArray(p.grudges) || !p.grudges.length) return '';
        const top = p.grudges.slice().sort((a, b) => b.w - a.w).slice(0, 3);
        const rows = top.map((g) => `<div>• <b>${grEsc(g.byName)}</b> — ${Math.round(g.w)}`
            + `${g.reason ? ` · <span class="text-slate-400">${grEsc(g.reason)}</span>` : ''}</div>`).join('');
        const rev = grudgeAgainst(p.id);
        return `<div class="mt-2 text-xs"><div class="text-amber-300">Ссоры и обиды</div>${rows}`
            + (rev.holders ? `<div class="text-slate-400">На него держат обиду: ${rev.holders} чел. (всего ${rev.total})</div>` : '')
            + '</div>';
    }

    // ---- подключение сети к жизни (субы билдера) -------------------------
    // 1) преступление: личная обида жертвы + переход к её близким
    function grudgeOnCrime(p, P, kind, witnesses) {
        if (!p || !P) return [];
        const K = (typeof CRIME_KINDS !== 'undefined' && CRIME_KINDS[kind]) || { name: kind, w: 1 };
        const base = kind === 'murder' ? 100 : kind === 'rape' ? 80 : kind === 'assault' ? 45 : 30;
        grudgeAdd(P, p.id, p.name, K.name, base);
        psyImpulse(P, 'resent', Math.round(base * 0.4));
        const spread = grudgeSpread(P, p.id, p.name, K.name, base);
        // свидетели тоже проникаются — но меньше
        for (const w of (witnesses || [])) {
            if (!w || w.id === P.id || w.id === p.id) continue;
            grudgeAdd(w, p.id, p.name, `видел(а), как ${p.name} — ${K.name.toLowerCase()}`, base * 0.35);
        }
        if (spread.length) {
            addChronicle(`🕸️ Обида за ${P.name} перешла к близким: ${spread.slice(0, 3).map((x) => x.name).join(', ')}${spread.length > 3 ? ' и др.' : ''}.`);
        }
        return spread;
    }

    // 2) ссора: обида в сеть (у ссоры нет «жертвы», оба в обиде)
    function grudgeOnQuarrel(p, q) {
        if (!p || !q) return;
        grudgeAdd(p, q.id, q.name, 'ссора', 18);
        grudgeAdd(q, p.id, p.name, 'ссора', 18);
        grudgeSpread(p, q.id, q.name, 'ссора за ' + p.name, 18);
        grudgeSpread(q, p.id, p.name, 'ссора за ' + q.name, 18);
    }
