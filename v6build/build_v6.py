#!/usr/bin/env python3
# Генератор evolution_sim_v6.html (3D-подача мира поверх v5).
# v6 = v5 (2D, md5 фиксирован) + «gg»-правки + вшитый three.js + движок V6.
# Запуск:  python3 v6build/build_v6.py   (из корня /home/user)
# Результат всегда собирается с нуля из v5 — правки в готовый v6 вносить нельзя.
import io, sys, hashlib, os

SRC    = "/home/user/evolution_sim_v5.html"
V5_MD5 = "679f536ea226a9186fba15ef9f358299"
OUT    = "/home/user/evolution_sim_v6.html"
THREE  = "/home/user/v6build/three.min.js"
ENGINE = "/home/user/v6build/engine.js"
PAINTED = "/home/user/v6build/painted_manifest.js"
PAINTED_PEOPLE = "/home/user/v6build/people_manifest.js"
PAINTED_ANIMALS = "/home/user/v6build/animals_manifest.js"
SPLASH_URI = "/home/user/v6build/splash_uri.txt"  # собрать: python3 qa/make_splash.py

s = io.open(SRC, encoding="utf-8").read()
got = hashlib.md5(s.encode("utf-8")).hexdigest()
if got != V5_MD5:
    print(f"ОШИБКА: v5 md5 {got} != {V5_MD5}; сначала проверьте evolution_sim_v5.html")
    sys.exit(1)

n = 0
def sub(tag, old, new, count=1):
    global s, n
    got_n = s.count(old)
    assert got_n == count, f"[{tag}] найдено {got_n}, ожидалось {count}"
    s = s.replace(old, new, count); n += 1

# ---------- «gg»-правки: функции отрисовки людей/зверей принимают необязательный 2D-контекст ----------
sub("gg1", "function drawPersonFB(p, sx, sy, H, o) {\n        const g = ctx,",
             "function drawPersonFB(p, sx, sy, H, o, gg) {\n        const g = gg || ctx,")
sub("gg2", "function drawAnimalFB(w, sx, sy, u) {\n        const g = ctx, A",
             "function drawAnimalFB(w, sx, sy, u, gg) {\n        const g = gg || ctx, A")
sub("gg3", "function drawPerson(p, sx, sy, H, o) {\n        if (o.s.dir && o.s.dir !== 'side') return drawPersonFB(p, sx, sy, H, o);\n        const g = ctx,",
             "function drawPerson(p, sx, sy, H, o, gg) {\n        if (o.s.dir && o.s.dir !== 'side') return drawPersonFB(p, sx, sy, H, o, gg);\n        const g = gg || ctx,")
sub("gg4", "function drawAnimal(w, sx, sy, u) {\n        const g = ctx;",
             "function drawAnimal(w, sx, sy, u, gg) {\n        const g = gg || ctx;")
sub("gg5", "return drawAnimalFB(w, sx, sy, u);", "return drawAnimalFB(w, sx, sy, u, gg);")
# походкой зверей управляет animalGait (render-side, от пройденного пути) — симуляционный инкремент фазы убираем
sub("animal-ph", "                a.ph += 0.22 * dtFrames * (a.kind === 'bird' ? 1.6 : 1) * (a.state === 'flee' ? 1.8 : 1);\n", "")

# ---------- 1) three.js — встроенный скрипт перед основным ----------
three = io.open(THREE, encoding="utf-8").read()
i = s.find("<script>\n    // Снимок исходного кода страницы")
assert i > 0, "якорь three.js не найден"
s = s[:i] + "<script>\n/*! three.js r161 (встроен, MIT) */\n" + three + "\n</script>\n    " + s[i:]
n += 1

# ---------- 2) CSS для 3D-слоя ----------
if not os.path.exists(SPLASH_URI):
    print("ОШИБКА: нет v6build/splash_uri.txt — соберите: python3 qa/make_splash.py")
    sys.exit(1)
splash_uri = io.open(SPLASH_URI, encoding="utf-8").read().strip()
NOISE = '''url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='160' height='160'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.9' numOctaves='2' stitchTiles='stitch'/%3E%3CfeColorMatrix type='matrix' values='0 0 0 0 1 0 0 0 0 0.96 0 0 0 0 0.88 0 0 0 0.06 0'/%3E%3C/filter%3E%3Crect width='160' height='160' filter='url(%23n)'/%3E%3C/svg%3E")'''
css = """    <style id="v6style">
        #threeCanvas { position: fixed; inset: 0; width: 100%; height: 100%; display: block; z-index: 1; cursor: grab; touch-action: none; user-select: none; -webkit-user-select: none; }
        #threeCanvas.dragging { cursor: grabbing; }
        #vignette3d { position: fixed; inset: 0; pointer-events: none; z-index: 2; opacity: 0; transition: opacity .45s;
            background: radial-gradient(118% 88% at 50% 42%, rgba(0,0,0,0) 52%, rgba(4,10,20,.34) 82%, rgba(2,6,16,.52) 100%); }
        body.mode3d #vignette3d { opacity: 1; }
        body.mode3d #worldCanvas { visibility: hidden; }
        #flash3d { position: fixed; inset: 0; pointer-events: none; z-index: 3; background: #eef3ff; opacity: 0; }
        body.mode3d .hud-panel, body.mode3d #rightPanel, body.mode3d #leftPanel { box-shadow: 0 18px 55px rgba(2,6,18,.6), 0 0 0 1px rgba(255,255,255,.04) inset; }
        #mode3dBar button { min-width: 34px; }
        #btnMode3D.active { background: linear-gradient(180deg, rgba(56,189,248,.35), rgba(2,132,199,.35)); border-color: rgba(125,211,252,.7); color: #e0f2fe; }

        /* ============ Этап 28 · рисованный «картографический» хром + заставка ============ */
        :root { --brass:#e8c574; --brass-hi:#f5e3b0; --sea-2:#101f26; --parch:#f3e9d2; --parch-dim:#cbb98a; }
        #topHeader {
            background-color: var(--sea-2) !important;
            background-image:
                radial-gradient(130% 175% at 8% -42%, rgba(245,227,176,.22), rgba(245,227,176,0) 55%),
                radial-gradient(130% 175% at 94% -42%, rgba(110,231,216,.17), rgba(110,231,216,0) 55%),
                linear-gradient(174deg, rgba(26,46,51,.96) 0%, rgba(16,31,38,.97) 52%, rgba(10,20,27,.98) 100%),
                __NOISE__;
            border: 1px solid rgba(232,197,116,.44) !important;
            border-radius: 18px !important;
            box-shadow: inset 0 1px 0 rgba(245,227,176,.42), inset 0 -2px 8px rgba(0,0,0,.5), 0 18px 46px rgba(0,0,0,.56) !important;
        }
        #topHeader .hdr-brandbox { border-color: rgba(232,197,116,.3) !important; }
        #topHeader .hdr-brand-title { color: var(--brass-hi) !important; text-shadow: 0 1px 1px rgba(0,0,0,.65), 0 0 16px rgba(232,197,116,.35); }
        #topHeader #hudDateEpoch { color: var(--parch-dim) !important; }
        .hdr-extra span[class*="bg-slate-900"] { background: rgba(24,20,12,.58) !important; border-color: rgba(232,197,116,.3) !important; }
        .glass-btn {
            background-color: rgba(38,33,22,.66) !important;
            background-image: linear-gradient(180deg, rgba(245,227,176,.15), rgba(245,227,176,.035) 46%, rgba(0,0,0,.18)) !important;
            border-color: rgba(232,197,116,.34) !important;
            color: var(--parch) !important;
            box-shadow: inset 0 1px 0 rgba(245,227,176,.3), 0 2px 9px rgba(0,0,0,.38) !important;
        }
        .glass-btn:hover { background-color: rgba(56,49,31,.78) !important; border-color: rgba(245,227,176,.62) !important; box-shadow: inset 0 1px 0 rgba(245,227,176,.4), 0 0 15px rgba(232,197,116,.3), 0 3px 11px rgba(0,0,0,.42) !important; }
        .glass-btn.active { background-image: linear-gradient(135deg, rgba(16,185,129,.38), rgba(232,197,116,.4)) !important; border-color: rgba(245,227,176,.74) !important; box-shadow: inset 0 1px 0 rgba(255,255,255,.35), 0 0 16px rgba(232,197,116,.3) !important; }
        .drawer {
            background-color: var(--sea-2) !important;
            background-image:
                radial-gradient(150% 120% at 50% -16%, rgba(245,227,176,.15), rgba(245,227,176,0) 55%),
                linear-gradient(178deg, rgba(24,44,49,.95), rgba(14,26,32,.96) 58%, rgba(9,17,23,.97)),
                __NOISE__;
            border: 1px solid rgba(232,197,116,.42) !important;
            box-shadow: inset 0 1px 0 rgba(245,227,176,.32), 0 22px 58px rgba(0,0,0,.62) !important;
        }
        .drawer-left::after { content:""; position:absolute; left:0; top:9%; bottom:9%; width:3px; border-radius:2px; background:linear-gradient(180deg, transparent, var(--brass) 30%, var(--brass-hi) 50%, var(--brass) 70%, transparent); opacity:.75; pointer-events:none; }
        .drawer-right::after { content:""; position:absolute; right:0; top:9%; bottom:9%; width:3px; border-radius:2px; background:linear-gradient(180deg, transparent, var(--brass) 30%, var(--brass-hi) 50%, var(--brass) 70%, transparent); opacity:.75; pointer-events:none; }
        .drawer .font-bold { color: var(--parch) !important; text-shadow: 0 1px 1px rgba(0,0,0,.7), 0 0 14px rgba(232,197,116,.28); }
        .drawer [class*="border-white"] { border-color: rgba(232,197,116,.3) !important; }
        .drawer [class*="bg-slate-900"] { background-color: rgba(26,22,13,.5) !important; border: 1px solid rgba(232,197,116,.18) !important; }
        #mobileBar { background: linear-gradient(180deg, rgba(24,44,49,.96), rgba(10,20,27,.98)) !important; border-top: 1px solid rgba(232,197,116,.4); box-shadow: 0 -8px 30px rgba(0,0,0,.5); border-radius: 14px; }
        #miniMap { border: 2px solid rgba(232,197,116,.6) !important; box-shadow: 0 0 0 3px rgba(18,14,6,.85), 0 12px 32px rgba(0,0,0,.6), 0 0 24px rgba(232,197,116,.28) !important; }
        #miniClock { color: var(--parch) !important; border-color: rgba(232,197,116,.4) !important; background: rgba(14,20,18,.72) !important; }
        /* ---------- заставка: AI-ключ-арт + медленный наезд камеры ---------- */
        #startScreen { background: #0a141d; }
        #splashCanvas { display: none !important; }
        #splashArt { position: absolute; inset: -7%; z-index: 0; background-image: url("__SPLASH__"); background-size: cover; background-position: center 58%; animation: ssKen 44s ease-in-out infinite alternate; will-change: transform; }
        @keyframes ssKen { from { transform: scale(1.04) translate(0.8%, 0.6%) } to { transform: scale(1.17) translate(-2.4%, -2.8%) } }
        /* ---------- prefers-reduced-motion: гасим Ken Burns и прочие «дыхания» ---------- */
        @media (prefers-reduced-motion: reduce) {
            #splashArt { animation: none !important; transform: scale(1.06) translate(0, 0) !important; will-change: auto !important; }
            #vignette3d { transition: none !important; }
            #flash3d { transition: none !important; }
            * { scroll-behavior: auto !important; }
        }
        .ss-vignette { z-index: 1; background:
            linear-gradient(180deg, rgba(6,12,20,.5) 0%, rgba(6,12,20,0) 22%, rgba(6,12,20,0) 52%, rgba(6,12,20,.68) 100%),
            radial-gradient(120% 92% at 50% 42%, rgba(0,0,0,0) 44%, rgba(2,6,14,.58) 100%) !important; }
        .ss-pane { z-index: 2; }
        .ss-kicker { color: var(--brass-hi) !important; opacity: .95 !important; text-shadow: 0 1px 10px rgba(0,0,0,.65); }
        .ss-sub { color: #efe8d4 !important; text-shadow: 0 2px 16px rgba(0,0,0,.8) !important; }
        .ss-btn { background: rgba(16,26,24,.6) !important; border: 1px solid rgba(232,197,116,.45) !important; color: #f7eed3 !important; backdrop-filter: blur(12px) !important; -webkit-backdrop-filter: blur(12px) !important; box-shadow: inset 0 1px 0 rgba(245,227,176,.32), 0 8px 22px rgba(0,0,0,.42) !important; }
        .ss-btn:hover:not(:disabled) { border-color: rgba(245,227,176,.8) !important; box-shadow: inset 0 1px 0 rgba(245,227,176,.45), 0 0 20px rgba(232,197,116,.35), 0 10px 26px rgba(0,0,0,.45) !important; }
        .ss-btn.primary { background: linear-gradient(155deg, #f7dd9a 0%, #e3b25c 38%, #c98a3a 78%, #a96628 100%) !important; color: #2e1c06 !important; border-color: #fbeec3 !important; box-shadow: 0 12px 36px rgba(227,178,92,.5), inset 0 1px 0 rgba(255,255,255,.75) !important; }
        .ss-btn.primary:hover:not(:disabled) { filter: brightness(1.07); box-shadow: 0 14px 44px rgba(247,221,154,.55), inset 0 1px 0 rgba(255,255,255,.8) !important; }
        .ss-timeline span { background: rgba(9,15,13,.66) !important; border-color: rgba(232,197,116,.38) !important; color: #eee5c8 !important; }
        .ss-timeline span.on { background: linear-gradient(160deg, #f7e3ac, #d9a94e) !important; color: #2e1c06 !important; border-color: #fff6da !important; box-shadow: 0 0 20px rgba(247,227,172,.6) !important; }
        .ss-card { background: linear-gradient(173deg, rgba(24,39,42,.94), rgba(12,22,27,.96)) !important; border: 1px solid rgba(232,197,116,.44) !important; box-shadow: 0 34px 90px rgba(0,0,0,.6), inset 0 1px 0 rgba(245,227,176,.3) !important; }
        .ss-label { color: var(--brass) !important; }
        .ss-label b { color: #fdf3cf !important; }
        .ss-chip.sel { background: rgba(217,155,63,.3) !important; border-color: var(--brass) !important; color: #fdf6dd !important; box-shadow: 0 0 0 1px rgba(232,197,116,.4) inset, 0 0 14px rgba(232,197,116,.25) !important; }
        .ss-era.sel { border-color: var(--brass) !important; box-shadow: 0 0 0 1px rgba(232,197,116,.45) inset, 0 10px 30px rgba(217,155,63,.3) !important; }
        .ss-preset { background: rgba(84,58,18,.4) !important; border-color: rgba(232,197,116,.4) !important; color: #f2e3b6 !important; }
    </style>
</head>"""
css = css.replace("__NOISE__", NOISE).replace("__SPLASH__", splash_uri)
sub("css", "</head>", css)

# ---------- 3) виньетка после worldCanvas ----------
sub("vignette", '<canvas id="worldCanvas"></canvas>', '<canvas id="worldCanvas"></canvas>\n    <div id="vignette3d"></div>\n    <div id="flash3d"></div>')
sub("splashArt", '<canvas id="splashCanvas"></canvas>', '<canvas id="splashCanvas"></canvas>\n        <div id="splashArt"></div>')

# ---------- 3a) ПРЕСТУПЛЕНИЯ КАК ДЕЙСТВИЕ В МИРЕ ----------
# Ставим сразу после psyTheft: там уже есть relGet/recordPersonCausalEvent,
# а наше преступление их использует. Вставляем ПЕРЕД блоком фракций, чтобы
# facTick/кражи и crimeWorldTick сосуществовали.
CRIMES = io.open(os.path.join(os.path.dirname(__file__), "crimes.js"), encoding="utf-8").read()
GRUDGES = io.open(os.path.join(os.path.dirname(__file__), "grudges.js"), encoding="utf-8").read()
DEBTS = io.open(os.path.join(os.path.dirname(__file__), "debts.js"), encoding="utf-8").read()
sub("crimes-def", "    function psyMeet(p, q, kind) {", CRIMES + "    function psyMeet(p, q, kind) {")
sub("grudges-def", "    function psyMeet(p, q, kind) {", GRUDGES + "    function psyMeet(p, q, kind) {")
sub("debts-def", "    function psyMeet(p, q, kind) {", DEBTS + "    function psyMeet(p, q, kind) {")

# шаг преступления в жизни: подход и сцена идут через lifeStep
sub("crimes-lifestep",
    "        if (--L.t <= 0) lifeFinish(p, adult, L);",
    "        if (p.crime) { crimeLifeTick(p, L); return; }\n"
    "        if (--L.t <= 0) lifeFinish(p, adult, L);")

# «pursue» — погоня стражи: не прерывается голодом, как crime
sub("crimes-lifelabel",
    "        drink: 'Пьёт воду из реки', fish: 'Рыбачит на пруду', swim: 'Купается'",
    "        drink: 'Пьёт воду из реки', fish: 'Рыбачит на пруду', swim: 'Купается',\n"
    "        crime: 'Идёт на преступление', pursue: 'Гонится за преступником'")

sub("crimes-lifeaction",
    "        drink: 'eat', fish: 'work', swim: 'rest' };",
    "        drink: 'eat', fish: 'work', swim: 'rest', crime: 'crime', pursue: 'law' };")

# гвардия и знать: преступления не прерывают сцену, но сон — да
sub("crimes-interrupt",
    "        if (sunNow() < -0.45 || p.energy < 12 || (p.hunger > 85 && L.act !== 'deliver') || (sim.weather === 'Шторм' && L.act !== 'deliver' && L.act !== 'home')) lifeAbort(p, L, false);",
    "        if (L.act === 'crime' || L.act === 'pursue') {\n"
    "            if (p.energy < 6) { if (p.crime) crimeAbort(p, 'выдохся'); else lifeAbort(p, L, false); }\n"
    "            return;                 // сцену не рвём серединой\n"
    "        }\n"
    "        if (sunNow() < -0.45 || p.energy < 12 || (p.hunger > 85 && L.act !== 'deliver') || (sim.weather === 'Шторм' && L.act !== 'deliver' && L.act !== 'home')) lifeAbort(p, L, false);")

# в жизни преступник не должен тут же решать «а не пойти ли мне поесть» — crime-finish
sub("crimes-finish",
    "            case 'court': lifeCourtOutcome(p, L); break;",
    "            case 'court': lifeCourtOutcome(p, L); break;\n"
    "            case 'crime': crimeAbort(p, 'прервался'); break;\n"
    "            case 'pursue': break;")

# решение: преступление выбирается как отдельный шанс, а не по таблице действий
sub("crimes-decide",
    "        const low = lifeLowStock(pop, si), foodRole = FOOD_ROLES.includes(p.role);",
    "        // криминал: не каждый тик, но именно этот человек может пойти на дело\n"
    "        if (adult && p.hp > 0 && p.legalStatus !== 'В тюрьме' && !p.crime && tick >= (p.crimeCool || 0)) {\n"
    "            if (Math.random() < 0.22 && crimePropensity(p) > 0.3) { if (crimeBegin(p)) return; }\n"
    "        }\n"
    "        const low = lifeLowStock(pop, si), foodRole = FOOD_ROLES.includes(p.role);")

# ---------- 3b) ФРАКЦИИ, ПАРТИИ, ГРУППЫ, КЛАНЫ ----------
# Вставляем сразу после psyTick: там уже есть все вспомогательные функции
# (relGet, isRelative, psyImpulse, recordPersonCausalEvent), на которые
# опирается система.
FACTIONS = io.open(os.path.join(os.path.dirname(__file__), "factions.js"), encoding="utf-8").read()
sub("factions-def", "    function emoMul(p) {", FACTIONS + "    function emoMul(p) {")

# панель фракций: рядом с «Фокусом на жителе», в ПРАВОМ лотке.
# Вставка по тексту «Вода и рельеф» попадала в левый лоток — там тоже есть
# блок с таким заголовком, и панель фракций оказывалась не на своём месте.
# Поэтому якорь — уникальная шапка правого лотка.
sub("factions-ui",
    '        <div class="glass-panel p-3 space-y-2">\n'
    '            <div class="flex items-center justify-between border-b border-white/15 pb-1.5">\n'
    '                <span class="font-bold text-sky-300">🧭 Фокус на жителе</span>',
    '        <div class="rounded-xl bg-slate-900/40 border border-white/10 p-2 space-y-1 text-[11px]">\n'
    '            <div class="flex items-center justify-between">\n'
    '                <span class="font-semibold text-amber-200">🚩 Фракции и кланы</span>\n'
    '                <span id="facAlert" class="text-[10px] text-slate-400"></span>\n'
    '            </div>\n'
    '            <div id="facBody" class="text-slate-200 space-y-0.5">Община ещё не разделилась на группы.</div>\n'
    '        </div>\n'
    '        <div class="glass-panel p-3 space-y-2">\n'
    '            <div class="flex items-center justify-between border-b border-white/15 pb-1.5">\n'
    '                <span class="font-bold text-sky-300">🧭 Фокус на жителе</span>')

# кнопка «создать фракцию» в панели Творца
sub("factions-btn",
    '                <button id="actGrowSettlement" type="button" class="glass-btn py-1 px-2 text-[11px] text-left col-span-2">🏙️ Развитие поселения / города</button>',
    '                <button id="actGrowSettlement" type="button" class="glass-btn py-1 px-2 text-[11px] text-left col-span-2">🏙️ Развитие поселения / города</button>\n'
    '                <button id="actFormFaction" type="button" class="glass-btn py-1 px-2 text-[11px] text-left">🚩 Новая фракция</button>')

# ---------- 3c) тик фракций в общем цикле симуляции ----------
# Раз в 120 тиков (≈4 раза в игровой день). Ставим рядом с psyTick, чтобы
# фракции жили на той же частоте, что и настроение людей.
sub("factions-tick",
    "                if ((sim.tickCount + i) % 60 === 0) psyTick(p, L);",
    "                if ((sim.tickCount + i) % 60 === 0) psyTick(p, L);\n"
    "                if (sim.tickCount % 120 === 0 && i === 0) { try { facTick(); } catch (e) { console.error('фракции:', e); } }")

# ---------- 3c2) цвет нашивки: фракция важнее старой военной метки ----------
# В 3D и 2D нашивка красится по FACTION_COL[p.faction], где ключи — только
# «Союз Севера»/«Лига Юга». С новыми фракциями все нашивки становились
# серыми (#8a8a8a). Добавляем живые имена фракций в таблицу цветов.
sub("factions-color-sync",
    "        // синхронизируем старый p.faction (по нему красятся нашивки и война)",
    "        // синхронизируем старый p.faction (по нему красятся нашивки и война)\n"
    "        // и подкладываем цвет фракции в FACTION_COL — иначе нашивка серая\n"
    "        if (typeof FACTION_COL !== 'undefined') {\n"
    "            for (const f of sim.factions) FACTION_COL[f.name] = f.color;\n"
    "            FACTION_COL['Нейтралы'] = '#8a8a8a';\n"
    "        }")

# ---------- 3c3) HUD «Партия»: показываем настоящую фракцию, а не строку-
# метку, которая не менялась годами. Берём самую влиятельную партию или
# артель, иначе честно говорим, что фракций ещё нет.
sub("factions-hud",
    "        setText('hudParty', `🚩 Партия: ${sim.party}`);",
    """        setText('hudParty', (() => {
            const fs = (sim.factions || []).filter(f => f.memberIds.length >= 2)
                .sort((a, b) => facWeight(b) - facWeight(a));
            const top = fs.find(f => f.kind === 'party') || fs[0];
            return top ? `🚩 ${top.name} (${top.memberIds.length})` : `🚩 Фракций пока нет`;
        })());""")

# ---------- 3c4) при спавне фракции нет: раньше жителя сразу записывали в
# «Союз Севера»/«Лигу Юга» по чётности — ребёнок рождался «в партии», которой
# не существует. Пусть фракцию даёт жизнь (клан/артель/партия), а не спавн.
sub("factions-spawn",
    "            faction: opts.faction || (sim.people.length % 2 === 0 ? 'Союз Севера' : 'Лига Юга'),",
    "            faction: opts.faction || null,\n"
    "            factionId: null,")

# ---------- 3d) панель фракций ----------
sub("factions-panel",
    "    function updateWatPanel() {",
    """    // Глиф вида фракции: эмодзи в этом рендере не грузятся (в HUD и кнопках
    // тоже пустые квадраты), поэтому в панели — буквенные знаки с цветом.
    function kindGlyph(kind) {
        return { clan: 'К', party: 'П', group: 'Г', faction: 'Ф' }[kind] || '•';
    }
    function updateFacPanel() {
        const el = document.getElementById('facBody');
        if (!el) return;
        facInit();
        const alert = document.getElementById('facAlert');
        const fs = sim.factions.slice().sort((a, b) => facWeight(b) - facWeight(a));
        if (alert) alert.innerHTML = fs.length
            ? `<b class="text-amber-200">${fs.length} ${fs.length === 1 ? 'группа' : 'группы'}</b>`
            : '<b class="text-slate-400">пока тихо</b>';
        if (!fs.length) {
            setHtml(el, '<div>Община ещё не разделилась: нет ни кланов, ни партий. Живите дольше — появятся.</div>');
            return;
        }
        const rows = fs.slice(0, 5).map((f, i) => {
            const k = facKindOf(f);
            const lead = sim.people.find((p) => p.id === f.leaderId);
            const moodCol = f.mood > 60 ? 'text-emerald-200' : f.mood > 35 ? 'text-amber-200' : 'text-rose-200';
            const moodIcon = f.mood > 60 ? '▲' : f.mood > 35 ? '●' : '▼';
            const moodWord = f.mood > 60 ? 'довольны' : f.mood > 35 ? 'ровно' : 'ропщут';
            return `<div class="border-t border-white/10 pt-0.5 ${i === 0 ? 'border-t-0 pt-0' : ''}">`
                + `<div><span style="color:${f.color};font-weight:700">${kindGlyph(f.kind)}</span> <b>${f.name}</b>`
                + ` <span class="text-slate-400">· ${f.memberIds.length} чел. · вес ${facWeight(f)}</span></div>`
                + `<div class="text-slate-400">${lead ? 'вожак: ' + lead.name : 'без вожака'}`
                + ` · <span class="${moodCol}">${moodIcon} ${moodWord} ${Math.round(f.mood)}</span>`
                + ` · казна ${Math.round(f.wealth)}</div></div>`;
        }).join('');
        const neutral = sim.people.filter((p) => !p.factionId).length;
        setHtml(el, rows + `<div class="text-slate-400">Вне фракций: ${neutral} из ${sim.people.length}</div>`);
    }
    function updateWatPanel() {""")

sub("factions-panel-call",
    "        try { updateSocPanel(); } catch (_) {}",
    "        try { updateSocPanel(); } catch (_) {}\n        try { updateFacPanel(); } catch (_) {}")

# ---------- 3e) кнопка «Новая фракция» ----------
sub("factions-handler",
    "        document.getElementById('actDeclareWar')?.addEventListener('click', () => { toggleWarState(); updateAllUi(); });",
    """        document.getElementById('actFormFaction')?.addEventListener('click', () => {
            facInit();
            const free = sim.people.filter((p) => isAdult(p) && !p.factionId && p.tr);
            if (free.length < 2) {
                addChronicle('🚩 Для новой фракции нужны хотя бы двое свободных взрослых.');
                playSoftSound('event'); updateAllUi(); return;
            }
            // тот, кто затевает: самый влиятельный из свободных
            free.sort((a, b) => (b.rep || 0) - (a.rep || 0));
            const founder = free[0];
            const kind = sim.factions.some((f) => f.kind === 'party') ? 'group' : 'party';
            const crew = [founder, ...free.slice(1, 4)];
            const f = facCreate(kind, { members: crew, idea: kind === 'party' ? 'order' : 'labor' });
            for (const p of crew) recordPersonCausalEvent(p, 19, `Основал(а) «${f.name}»`, f.name, 7.0);
            addChronicle(`${facKindOf(f).icon} ${founder.name} основал(а) ${facKindOf(f).word} «${f.name}» — ${crew.length} чел.`);
            playSoftSound('event');
            updateAllUi();
        });
        document.getElementById('actDeclareWar')?.addEventListener('click', () => { toggleWarState(); updateAllUi(); });""")

# ---------- 3f) война по фракциям вместо чётности индекса ----------
sub("factions-war",
    "            sim.people.forEach((p, idx) => {\n                p.faction = idx % 2 === 0 ? sim.war.factions[0] : sim.war.factions[1];",
    "            sim.people.forEach((p, idx) => {\n                // делим не по чётности, а по фракциям, если они есть\n                if (!facAssignWar()) p.faction = idx % 2 === 0 ? sim.war.factions[0] : sim.war.factions[1];")

# ---------- 4) кнопки 3D в шапке (видимы и на мобильном) ----------
bar = """            <button id="btnNewWorld" type="button" class="hdr-extra glass-btn px-2.5 py-1 text-xs">🌱 Новый мир</button>
            <div id="mode3dBar" class="flex items-center gap-1 ml-1">
                <button id="btnMode3D" type="button" class="glass-btn px-2.5 py-1 text-xs font-semibold" title="Переключение 3D/2D">3D ✓</button>
                <button id="btnRotL" type="button" class="glass-btn px-2 py-1 text-xs" title="Повернуть камеру влево (Q)">⟲</button>
                <button id="btnRotR" type="button" class="glass-btn px-2 py-1 text-xs" title="Повернуть камеру вправо (E)">⟳</button>
                <button id="btnTiltU" type="button" class="glass-btn px-2 py-1 text-xs" title="Камера выше (R)">▴</button>
                <button id="btnTiltD" type="button" class="glass-btn px-2 py-1 text-xs" title="Камера ниже (F)">▾</button>
            </div>"""
sub("mode3dBar", '            <button id="btnNewWorld" type="button" class="hdr-extra glass-btn px-2.5 py-1 text-xs">🌱 Новый мир</button>', bar)

# ---------- 5) движок перед стартом цикла (+ манифест рисованных спрайтов) ----------
if not os.path.exists(PAINTED):
    print("ОШИБКА: нет v6build/painted_manifest.js — сначала выполните: python3 qa/paint_sprites.py")
    sys.exit(1)
engine = io.open(ENGINE, encoding="utf-8").read()
manifest = io.open(PAINTED, encoding="utf-8").read()
if not os.path.exists(PAINTED_PEOPLE):
    print("ОШИБКА: нет v6build/people_manifest.js — сначала выполните: python3 qa/paint_people.py")
    sys.exit(1)
people_manifest = io.open(PAINTED_PEOPLE, encoding="utf-8").read()
if not os.path.exists(PAINTED_ANIMALS):
    print("ОШИБКА: нет v6build/animals_manifest.js — сначала выполните: python3 qa/paint_animals.py")
    sys.exit(1)
animals_manifest = io.open(PAINTED_ANIMALS, encoding="utf-8").read()
sub("painted", "\n    requestAnimationFrame(mainLoop);\n    </script>",
    "\n    // --- рисованные спрайты деревьев/скал (data-URI) ---\n    " + manifest + "\n    // --- рисованные жители (data-URI) ---\n    " + people_manifest + "\n    // --- рисованные звери (data-URI) ---\n    " + animals_manifest + "\n" + engine + "    requestAnimationFrame(mainLoop);\n    </script>")

# ---------- 6) renderWorld: 3D-путь ----------
sub("renderWorld",
    "    function renderWorld() {\n        const g = ctx;",
    "    function renderWorld() {\n        if (window.__V6 && window.__V6.enabled) { try { window.__V6.frame(); } catch (rerr) { console.error('3D кадр:', rerr); } return; }\n        const g = ctx;")

# ---------- 7a) лес на склонах: тип дерева не должен зависеть только от высоты ----------
# Было: `if (h > 0.58 || (f > 0.6 && rnd() < 0.34)) type = 'pine'`
# → на склонах выше 0.62 при любом климате вырастала ТОЛЬКО сосна (замер:
#   0.62–0.72: pine 232, oak 51, bush 18 — лиственного подлеска нет).
# Влажность там нормальная (0.52 против 0.55 в низине), то есть это было
# правило высоты, а не климата. Теперь на средних склонах сосна конкурирует
# с берёзой и дубом, на крутых остаётся хвойной, но с берёзой-«первопроходцем»,
# а на гребне появляется альпийский кустарник — раньше полоса 0.72–0.80 была
# пустой (только камни), из-за чего лес выглядел срезанным по высоте.
sub("slope-types",
    "                    let type = 'oak';\n"
    "                    if (h > 0.58 || (f > 0.6 && rnd() < 0.34)) type = 'pine';\n"
    "                    else if (rnd() < 0.18) type = 'birch';",
    "                    let type = 'oak';\n"
    "                    const slopeK = h > 0.66 ? 0.80 : h > 0.62 ? 0.55 : h > 0.58 ? 0.18 : 0;\n"
    "                    // slopeK — доля хвойных на склоне; остальное делят дуб и берёза\n"
    "                    if (rnd() < slopeK + (f > 0.6 ? 0.22 : 0)) type = 'pine';\n"
    "                    else if (rnd() < (h > 0.60 ? 0.42 : 0.18)) type = 'birch';")

# подлесок и альпийский стланик на крутом склоне и гребне
sub("slope-scrub",
    "                if (h > 0.72) {\n"
    "                    if (rnd() < 0.18) gfx.trees.push({ x: wx, y: wy, type: 'rock', s: 0.7 + rnd() * 0.9, flip: rnd() < 0.5, hide: false });\n"
    "                    continue;\n"
    "                }",
    "                if (h > 0.72) {\n"
    "                    const rr0 = rnd();\n"
    "                    if (rr0 < 0.18) gfx.trees.push({ x: wx, y: wy, type: 'rock', s: 0.7 + rnd() * 0.9, flip: rnd() < 0.5, hide: false });\n"
    "                    // альпийский стланик: мелкий кустарник, прижатый к земле\n"
    "                    else if (rr0 < 0.26) gfx.trees.push({ x: wx, y: wy, type: 'bush', s: 0.45 + rnd() * 0.25, flip: rnd() < 0.5, hide: false, sway: rnd() * 6.28 });\n"
    "                    continue;\n"
    "                }")

# раньше на верхнем склоне не было подлеска вообще
sub("slope-undergrowth",
    "                } else if (r < pTree + 0.07 && f < 0.8) {\n"
    "                    gfx.trees.push({ x: wx, y: wy, type: rnd() < 0.2 ? 'rock' : 'bush', s: 0.7 + rnd() * 0.7, flip: rnd() < 0.5, hide: false });\n"
    "                }",
    "                } else if (r < pTree + (h > 0.58 ? 0.12 : 0.07) && f < 0.8) {\n"
    "                    // на склонах подлеска не было вовсе — добавляем, но мельче и реже\n"
    "                    const hk = h > 0.58 ? 0.78 : 1;\n"
    "                    gfx.trees.push({ x: wx, y: wy, type: rnd() < 0.2 ? 'rock' : 'bush', s: (0.7 + rnd() * 0.7) * hk, flip: rnd() < 0.5, hide: false });\n"
    "                }")

# ---------- 7) пересборка мира при готовности ----------
sub("ready-hook", "gfx.ready = true;", "gfx.ready = true; if (window.__V6 && window.__V6.rebuild) window.__V6.rebuild();")

# стражи гонятся и мир рожает преступников — в общий тик
sub("crimes-worldtick",
    "                if (sim.tickCount % 120 === 0 && i === 0) { try { facTick(); } catch (e) { console.error('фракции:', e); } }",
    "                if (sim.tickCount % 120 === 0 && i === 0) { try { facTick(); } catch (e) { console.error('фракции:', e); } }\n"
    "                if (sim.tickCount % 600 === 0 && i === 0) { try { crimeWorldTick(); } catch (e) { console.error('преступления:', e); } }")


# ---------- 3g) статусы преступления в personStatus ----------
# Якорь "if (p.hp < 30) return ST.hurt;" не встречается: в v5 эта строка уже
# с отступом иначе. Правим по точной строке целиком.
sub("crimes-status",
    "    function personStatus(p) {\n        const L = p.life || {}, tick = sim.tickCount, adult = isAdult(p);\n        if (p.hp < 30) return ST.hurt;",
    "    function personStatus(p) {\n        const L = p.life || {}, tick = sim.tickCount, adult = isAdult(p);\n"
    "        // тюрьма, жертва и побег видны над головой раньше всего прочего\n"
    "        if (p.legalStatus === 'В тюрьме') return ST.prison;\n"
    "        if ((p.crimeVictimUntil || 0) > tick) return ST.victim;\n"
    "        if (p.wanted > 0 && L.act === 'flee') return ST.wanted;\n"
    "        if (p.hp < 30) return ST.hurt;")

# ---------- 3h) новые состояния ST: преступление, погоня, тюрьма ----------
# Правка выше не сработала (якорь `const ST_BY_ACT = { eat: 'eat',` встречается,
# но вставка шла ДО определения ST_BY_ACT и молча не применилась). Вставляем
# здесь, перед personStatus, где ST уже есть.
sub("crimes-st",
    "    const ST_BY_ACT = { eat: 'eat', eatcarry: 'eat',",
    "    // Преступление, погоня и тюрьма — состояния того же класса, что и дела:\n"
    "    // их видно над головой, а не только в таблице.\n"
    "    Object.assign(ST, {\n"
    "        crime:  { k: 'crime',  g: 'X', c: '#7c3aed', t: 'Идёт на преступление', pulse: 1 },\n"
    "        pursue: { k: 'pursue', g: '!', c: '#2563eb', t: 'Гонится за преступником', pulse: 1 },\n"
    "        prison: { k: 'prison', g: '||', c: '#475569', t: 'Под стражей' },\n"
    "        victim: { k: 'victim', g: 'v', c: '#be123c', t: 'Пострадал(а)', pulse: 1 },\n"
    "        wanted: { k: 'wanted', g: '!', c: '#e11d48', t: 'В розыске', pulse: 1 }\n"
    "    });\n"
    "    const ST_BY_ACT = { eat: 'eat', eatcarry: 'eat',")

sub("crimes-stbyact",
    "        drink: 'drink', fish: 'fish', swim: 'swim' };",
    "        drink: 'drink', fish: 'fish', swim: 'swim', crime: 'crime', pursue: 'pursue' };")

# ---------- 3i) погоня догоняет живую цель, а не точку ----------
sub("crimes-pursue-follow",
    "        if ((L.act === 'hunt' || L.act === 'court' || L.act === 'social' || L.act === 'share') && (tick + (p.age | 0)) % 20 === 0) {",
    "        if (L.act === 'pursue' && p.crimeLead) {\n"
    "            // догоняем живую цель, а не точку: преступник не стоит на месте.\n"
    "            // Только для стражи: у кровной мести crimeLead нет, и прежняя\n"
    "            // версия без проверки отменяла мстителю действие каждый тик.\n"
    "            const lead = p.crimeLead;\n"
    "            const t = lead && sim.people.find((q) => q.id === lead.suspectId);\n"
    "            if (!t) { lifeAbort(p, L, false); p.crimeLead = null; return; }\n"
    "            L.x = t.x; L.y = t.y;\n"
    "        }\n"
    "        if ((L.act === 'hunt' || L.act === 'court' || L.act === 'social' || L.act === 'share') && (tick + (p.age | 0)) % 20 === 0) {")

# ---------- 3j) стража думает каждый тик, ещё до early-return из lifeWalk ----------
sub("crimes-guardtick-top",
    "        if ((sim.tickCount + idx) % 40 === 0) lifeInterrupt(p, L);",
    "        if ((sim.tickCount + idx) % 40 === 0) lifeInterrupt(p, L);\n"
    "        // Погоня не должна ждать: lifeWalk делает return, и хук ниже него\n"
    "        // просто не выполнялся, пока стражник шёл. Проверяем до ходьбы.\n"
    "        if (p.crimeLead && (p.role || '').includes('Страж')) crimeGuardTick(p);")

# ---------- 3k) в карточке жителя — срок, розыск, жертва ----------
sub("crimes-cardhtml",
    "            ${econCardHtml(p)}",
    "            ${crimeCardHtml(p)}${econCardHtml(p)}")

sub("crimes-cardhtml-def",
    "    function econCardHtml(p) {",
    "    // Преступление видно не только в хронике: срок, розыск и след жертвы —\n"
    "    // в карточке выбранного жителя.\n"
    "    function crimeCardHtml(p) {\n"
    "        const inPrison = p.legalStatus === 'В тюрьме';\n"
    "        const wanted = p.wanted || 0;\n"
    "        const victim = (p.crimeVictimUntil || 0) > sim.tickCount;\n"
    "        const vowNow = Array.isArray(p.kinVendetta) && p.kinVendetta.length;\n"
    "        const preyNow = sim.people.some((q) => Array.isArray(q.kinVendetta) && q.kinVendetta.includes(p.id));\n"
    "        // Клятва мести видна ДО дела: раньше карточка возвращала пустоту,\n"
    "        // пока человек не попал в розыск, и родня выглядела как все.\n"
    "        if (!inPrison && wanted < 0.5 && !victim && !vowNow && !preyNow) return '';\n"
    "        const rows = [];\n"
    "        if (inPrison) rows.push(`<div>Срок: <b class=\"text-slate-200\">ещё ${Math.max(0, (p.prisonTicks || 0) / DAY_TICKS).toFixed(1)} дн.</b> · <span class=\"text-slate-400\">под стражей</span></div>`);\n"
    "        if (wanted >= 0.5) rows.push(`<div>Розыск: <b class=\"text-rose-300\">${wanted.toFixed(1)} / 10</b> · ${wanted > 6 ? 'стражники ищут' : 'под подозрением'}</div>`);\n"
    "        if (victim) rows.push(`<div>Пострадал(а) от <b class=\"text-rose-300\">${(p.crimeVictimBy && (sim.people.find((q) => q.id === p.crimeVictimBy) || {}).name) || 'нападения'}</b></div>`);\n"
    "        const last = (p.crimeHistory || []).slice(-1)[0];\n"
    "        if (last) rows.push(`<div class=\"text-slate-400\">Последнее дело: ${CRIME_KINDS[last.kind] ? CRIME_KINDS[last.kind].t : last.kind}</div>`);\n"
    "        if (p.courtDays && inPrison) rows.push(`<div>Приговор: <b class=\"text-amber-200\">${p.courtDays} дн.</b> — решил сход</div>`);\n"
    "        const vow = (p.kinVendetta || []).map((id) => (sim.people.find((q) => q.id === id) || {}).name).filter(Boolean);\n"
    "        if (vow.length) rows.push(`<div class=\"text-rose-200\">🩸 Мстит: ${vow.join(', ')}</div>`);\n"
    "        const prey = sim.people.filter((q) => Array.isArray(q.kinVendetta) && q.kinVendetta.includes(p.id)).map((q) => q.name);\n"
    "        if (prey.length) rows.push(`<div class=\"text-rose-200\">Кровники: ${prey.slice(0, 3).join(', ')}</div>`);\n"
    "        return `<div class=\"rounded-lg bg-rose-900/25 border border-rose-400/25 p-1.5 text-[10px] space-y-0.5\">\n"
    "            <div class=\"font-semibold text-rose-300\">\u2696\ufe0f Право и преступление</div>${rows.join('')}</div>`;\n"
    "    }\n"
    "    function econCardHtml(p) {")

# ---------- 3l) на преступление и в погоню идут быстрее ----------
# Жертва гуляет с той же скоростью 0.45, что и преступник, поэтому догнать
# её было невозможно в принципе: дистанция не сокращалась, дело бросалось,
# а в тестах это выглядело как случайный флейк. Идущий на дело человек
# торопится — и это честно видно по походке.
sub("crimes-speed",
    "        const sp = (p.preg ? 0.34 : adult ? 0.45 : 0.38) * (sim.weather === 'Снег' ? 0.85 : 1);",
    "        const sp0 = (p.preg ? 0.34 : adult ? 0.45 : 0.38) * (sim.weather === 'Снег' ? 0.85 : 1);\n"
    "        // На дело и в погоню идут быстрее; тот, кто УХОДИТ от погони (погоня\n"
    "        // идёт по его следу, он не идёт ни на кого), тоже прибавляет, но меньше.\n"
    "        // Раньше у всех была одна скорость, и преступник физически не мог ни\n"
    "        // догнать жертву, ни настигнуть убегающего: дело бросалось «само».\n"
    "        const hunted = L.act !== 'pursue' && sim.people.some((q) => q !== p && q.crimeLead &&\n"
    "            q.crimeLead.suspectId === p.id && q.crimeLead.until > sim.tickCount);\n"
    "        const sp = (L.act === 'crime' || L.act === 'pursue') ? sp0 * 1.45 : hunted ? sp0 * 1.25 : sp0;")

# ---------- 3m) сеть взаимных обид ----------
# Обида была точкой: отношением с обидчиком. Теперь она переходит к близким
# пострадавшего и живёт неделю с лишним — так складывается сеть, в которой
# у вражды есть история, а не только текущее настроение.
sub("grudges-crime",
    "        crimeMemory(p, P, C.kind, result, witnesses);",
    "        crimeMemory(p, P, C.kind, result, witnesses);\n"
    "        try { grudgeOnCrime(p, P, C.kind, witnesses); } catch (e) { console.error('обиды:', e); }")

sub("grudges-quarrel",
    "    function psyQuarrel(p, q) {",
    "    function psyQuarrel(p, q) {\n"
    "        try { grudgeOnQuarrel(p, q); } catch (e) { console.error('обиды:', e); }")

sub("grudges-forgive",
    "            else if (r.en && r.a > -8) { r.en = 0; psyImpulse(a, 'resent', -20);",
    "            else if (r.en && r.a > -8) { r.en = 0; try { grudgeForgive(a, b); } catch (e) {} psyImpulse(a, 'resent', -20);")

# остывание обид — раз в сутки в главном цикле людей
# Обиды остывают по ПРОШЕДШИМ суткам, а не «когда тик делится на DAY_TICKS»:
# главный цикл заходит сюда раз в 600 тиков, а сутки не кратны 600 — проверка
# на делимость могла не срабатывать вовсе, и обиды стояли как вкопанные.
sub("grudges-tick",
    "                if (sim.tickCount % 600 === 0 && i === 0) { try { crimeWorldTick(); }",
    "                if (sim.tickCount % 600 === 0 && i === 0) {\n"
    "                    const _days = Math.floor(sim.tickCount / DAY_TICKS);\n"
    "                    if (_days > (sim._grudgeDay || 0)) { sim._grudgeDay = _days; try { grudgeTick(); } catch (e) {} }\n"
    "                    try { crimeWorldTick(); }")

# карточка жителя: с кем в ссоре
sub("grudges-card",
    "            ${crimeCardHtml(p)}${econCardHtml(p)}",
    "            ${crimeCardHtml(p)}${econCardHtml(p)}${(typeof grudgeCardHtml === 'function') ? grudgeCardHtml(p) : ''}")

# ---------- 3n) долги и кабала ----------
# Деньги были, а долга не было: нужда рождала кражу «сама по себе». Теперь
# человек занимает, кредитор ждёт, а не вернул — идёт отрабатывать.
sub("debts-day",
    "        econHiring(sim.firms.filter((f) => !f.closed), adults);",
    "        try { debtDay(); } catch (e) { console.error('долги:', e); }\n"
    "        econHiring(sim.firms.filter((f) => !f.closed), adults);")

sub("debts-card",
    "            ${crimeCardHtml(p)}${econCardHtml(p)}${(typeof grudgeCardHtml === 'function') ? grudgeCardHtml(p) : ''}",
    "            ${crimeCardHtml(p)}${econCardHtml(p)}${(typeof grudgeCardHtml === 'function') ? grudgeCardHtml(p) : ''}"
    "${(typeof debtCardHtml === 'function') ? debtCardHtml(p) : ''}")

# кабала — это действие в мире: человек уходит работать на двор кредитора
sub("debts-bondtick",
    "        if (L.act === 'idle') lifeDecide(p, adult, L);",
    "        if (typeof debtBondTick === 'function' && p.bond && debtBondTick(p)) { if (L.walk) lifeWalk(p, adult, L); return; }\n"
    "        if (L.act === 'idle') lifeDecide(p, adult, L);")

# ---------- 3o) prefers-reduced-motion: спокойный режим для всего мира ----------
# Раньше настройка гасила только пульс значков. Вода продолжала течь, облака
# плыть, жители и звери — дышать и покачиваться. Для тех, кому движение мешает,
# это главное, а не значки.
sub("reduced-water",
    "                V.water.material.map.offset.x += dt * 0.014;\n                V.water.material.map.offset.y += dt * 0.007;",
    "                if (!V6_REDUCED) {\n"
    "                    V.water.material.map.offset.x += dt * 0.014;\n"
    "                    V.water.material.map.offset.y += dt * 0.007;\n"
    "                }")

sub("reduced-clouds-acc",
    "            get water() { return V.water; },",
    "            get water() { return V.water; },\n"
    "            get clouds() { return V.clouds; },")

sub("reduced-clouds",
    "                    c.position.x += dt * (6 + (i % 3) * 2.4);",
    "                    if (!V6_REDUCED) c.position.x += dt * (6 + (i % 3) * 2.4);")

sub("reduced-people-bob",
    "                const bob = Math.sin(sim.tickCount * 0.07 + (p.id.charCodeAt(2) || 7)) * 2.4;",
    "                const bob = V6_REDUCED ? 0 : Math.sin(sim.tickCount * 0.07 + (p.id.charCodeAt(2) || 7)) * 2.4;")

sub("reduced-animals",
    "                const breathe = (1 - Math.min(1, mv)) * Math.sin((now || 0) * 0.0016 + (S.seed || 1)) * 0.035;",
    "                const breathe = V6_REDUCED ? 0 : (1 - Math.min(1, mv)) * Math.sin((now || 0) * 0.0016 + (S.seed || 1)) * 0.035;")

sub("reduced-animals-bob",
    "                const bob = Math.abs(Math.sin(S.phase || 0)) * Math.min(1, mv) * baseW * 0.05;",
    "                const bob = V6_REDUCED ? 0 : Math.abs(Math.sin(S.phase || 0)) * Math.min(1, mv) * baseW * 0.05;")

# ---------- 3p) читаемость значков и постоянная панель сводки ----------
# 1) Значки состояний. Текстура рисуется в системе 64×64 и раньше ставилась на
#    13 px — детали (личико, значок дела) смазывались в кашу. Теперь базовый
#    размер крупнее, а толщина обводки и черт растёт вместе с ним, чтобы
#    рисунок оставался контурным, а не «жирным».
sub("badge-px",
    "                const pxBase = zoomNow > 1.15 ? 18 : 13;",
    "                const pxBase = zoomNow > 1.15 ? 26 : 19;")

sub("badge-max",
    "                let sc = Math.min(pxTarget * worldPerPx, H * 1.25);",
    "                let sc = Math.min(pxTarget * worldPerPx, H * 1.9);")

# 2) Панель сводки: постоянная, сбоку от миникарты. Жителей, время от
#    сотворения мира, еда, настрой, эпоха, поселение, криминал, война.
#    Данные уже считаются в updateAllUi — здесь только показ.
sub("hud-summary-css",
    "        #miniClock { font-size: 12px;",
    "        #worldBrief { display: flex; flex-direction: column; gap: 1px; min-width: 168px; padding: 7px 10px;\n"
    "            border-radius: 13px; background: rgba(8,15,31,.66); border: 1px solid rgba(255,255,255,.18);\n"
    "            backdrop-filter: blur(10px); -webkit-backdrop-filter: blur(10px); font-size: 11px; line-height: 1.45;\n"
    "            color: #cbd5e1; box-shadow: 0 8px 26px rgba(0,0,0,.45); }\n"
    "        #worldBrief .wb-row { display: flex; justify-content: space-between; gap: 10px; }\n"
    "        #worldBrief .wb-row b { color: #e2e8f0; font-weight: 700; }\n"
    "        #worldBrief .wb-title { font-weight: 800; font-size: 10px; letter-spacing: .06em; text-transform: uppercase; color: #6ee7b7; margin-bottom: 1px; }\n"
    "        body.cinema-mode #worldBrief, body.ss-open #worldBrief { display: none; }\n"
    "        @media (max-width: 767px) { #worldBrief { min-width: 132px; padding: 5px 8px; font-size: 10px; } }\n"
    "        #miniClock { font-size: 12px;")

sub("hud-summary-dom",
    '    <div id="miniWrap"><canvas id="miniMap" width="336" height="336"></canvas><div id="miniClock"></div></div>',
    '    <div id="miniWrap"><canvas id="miniMap" width="336" height="336"></canvas>\n'
    '        <div id="worldBrief">\n'
    '            <div class="wb-title">Сводка мира</div>\n'
    '            <div class="wb-row"><span>👥 Жителей</span><b id="wbPeople">—</b></div>\n'
    '            <div class="wb-row"><span>🎂 Возраст мира</span><b id="wbAge">—</b></div>\n'
    '            <div class="wb-row"><span>🍖 Еда</span><b id="wbFood">—</b></div>\n'
    '            <div class="wb-row"><span>😊 Настрой</span><b id="wbMood">—</b></div>\n'
    '            <div class="wb-row"><span>🏘️ Поселение</span><b id="wbStage">—</b></div>\n'
    '            <div class="wb-row"><span>⚖️ Криминал</span><b id="wbCrime">—</b></div>\n'
    '            <div class="wb-row"><span>⚔️ Мир</span><b id="wbPeace">—</b></div>\n'
    '        </div>\n'
    '        <div id="miniClock"></div></div>')

# наполнение панели — в конце updateAllUi, где уже посчитаны avgMorale и stageSpec
sub("hud-summary-fill",
    "        const eliteCount = sim.people.filter((p) => p.socialClass.includes('элита')).length;",
    "        // панель сводки: то, что нужно постоянно и без ухода вглубь\n"
    "        try {\n"
    "            // «Возраст мира» — в понятиях самой игры: день от сотворения,\n"
    "            // год и сезон. Выдуманные «месяцы по 30 дней» путали с сезонами.\n"
    "            const days = Math.floor(sim.tickCount / DAY_TICKS);\n"
    "            setText('wbPeople', `${sim.people.length} • 👶 ${kids}`);\n"
    "            setText('wbAge', `день ${days} · Г${sim.year} ${SEASONS[sim.seasonIndex].toLowerCase()}`);\n"
    "            setText('wbFood', `${Math.round(sim.resources.food)}`);\n"
    "            setText('wbMood', `${avgMorale}%`);\n"
    "            setText('wbStage', `${stageSpec.level}/6`);\n"
    "            setText('wbCrime', `${Math.round(sim.crimeIndex)}%`);\n"
    "            setText('wbPeace', sim.war?.active ? '⚔️ война' : 'мир');\n"
    "        } catch (e) {}\n"
    "        const eliteCount = sim.people.filter((p) => p.socialClass.includes('элита')).length;")

io.open(OUT, "w", encoding="utf-8").write(s)
print("правок:", n, "| размер:", round(len(s) / 1024), "КБ | md5:", hashlib.md5(s.encode("utf-8")).hexdigest())
