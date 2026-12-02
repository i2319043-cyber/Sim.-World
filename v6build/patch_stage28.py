#!/usr/bin/env python3
# Этап 28: заставка (AI-ключ-арт) + картографический хром. Патч build_v6.py.
import io

p = "/home/user/v6build/build_v6.py"
s = io.open(p, encoding="utf-8").read()

# 1) константа SPLASH_URI
old = 'PAINTED_PEOPLE = "/home/user/v6build/people_manifest.js"\n'
new = ('PAINTED_PEOPLE = "/home/user/v6build/people_manifest.js"\n'
       'SPLASH_URI = "/home/user/v6build/splash_uri.txt"  # собрать: python3 qa/make_splash.py\n')
assert s.count(old) == 1
s = s.replace(old, new, 1)

# 2) до css: загрузка uri + NOISE
old = 'css = """    <style id="v6style">\n'
new = '''if not os.path.exists(SPLASH_URI):
    print("ОШИБКА: нет v6build/splash_uri.txt — соберите: python3 qa/make_splash.py")
    sys.exit(1)
splash_uri = io.open(SPLASH_URI, encoding="utf-8").read().strip()
NOISE = 'url("data:image/svg+xml,%3Csvg xmlns=\'http://www.w3.org/2000/svg\' width=\'160\' height=\'160\'%3E%3Cfilter id=\'n\'%3E%3CfeTurbulence type=\'fractalNoise\' baseFrequency=\'0.9\' numOctaves=\'2\' stitchTiles=\'stitch\'/%3E%3CfeColorMatrix type=\'matrix\' values=\'0 0 0 0 1 0 0 0 0 0.96 0 0 0 0 0.88 0 0 0 0.06 0\'/%3E%3C/filter%3E%3Crect width=\'160\' height=\'160\' filter=\'url(%23n)\'/%3E%3C/svg%3E")'
css = """    <style id="v6style">
'''
assert s.count(old) == 1
s = s.replace(old, new, 1)

# 3) chrome-эпилог: вставляем в конец css-литерала + строку замены плейсхолдеров
chrome = """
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
"""

old = "        #btnMode3D.active { background: linear-gradient(180deg, rgba(56,189,248,.35), rgba(2,132,199,.35)); border-color: rgba(125,211,252,.7); color: #e0f2fe; }\n    </style>\n</head>\"\"\""
new = ("        #btnMode3D.active { background: linear-gradient(180deg, rgba(56,189,248,.35), rgba(2,132,199,.35)); border-color: rgba(125,211,252,.7); color: #e0f2fe; }\n"
       + chrome
       + "    </style>\n</head>\"\"\"\ncss = css.replace(\"__NOISE__\", NOISE).replace(\"__SPLASH__\", splash_uri)")
assert s.count(old) == 1
s = s.replace(old, new, 1)

# 4) sub()-правило: слой ключ-арта после canvas заставки (встраиваем в генератор)
old = """sub("vignette", '<canvas id="worldCanvas"></canvas>', '<canvas id="worldCanvas"></canvas>\\n    <div id="vignette3d"></div>\\n    <div id="flash3d"></div>')"""
new = old + "\nsub(\"splashArt\", '<canvas id=\"splashCanvas\"></canvas>', '<canvas id=\"splashCanvas\"></canvas>\\n        <div id=\"splashArt\"></div>')"
assert s.count(old) == 1
s = s.replace(old, new, 1)

io.open(p, "w", encoding="utf-8").write(s)
print("build_v6.py обновлён")
