#!/usr/bin/env python3
"""Однокомандное восстановление среды для QA (Playwright + Chromium + WebGL).

Запуск:  python3 qa/setup_env.py          (нужен sudo для ldconfig и заглушек NSS)

Зачем: в этой песочнице `cdn.playwright.dev` и `deb.debian.org` закрыты, поэтому
штатные `playwright install` / `install-deps` падают. Обход (проверен):
  1) pip-пакеты в --user (системный /usr/include/python3.11 закрыт);
     в песочнице no_user_site=1 → нужен PYTHONPATH (см. ниже);
  2) браузер @sparticuz/chromium из npm (registry.npmjs.org открыт),
     распаковывается в /tmp/chromium вместе с libEGL/libGLESv2/libvk_swiftshader;
  3) Chromium требует libnspr4/libnss3/libnssutil3 — собираем заглушки ровно под
     те UND-символы, которых нет в системных библиотеках, и кладём в ldconfig;
  4) в кэш Playwright кладём СИМЛИНК на /tmp/chromium (копия ломает WebGL:
     рядом нет ресурсов, и `--use-angle=swiftshader` выдаёт NO_WEBGL);
  5) проверяем фактический WebGL2.

ВНИМАНИЕ: после восстановления QA-скрипты надо запускать с
    export PYTHONPATH=/home/user/.local/lib/python3.11/site-packages
"""
import os, subprocess, sys, textwrap, collections

SITE = "/home/user/.local/lib/python3.11/site-packages"
PW = "/home/user/.cache/ms-playwright"
CHROME = "/tmp/chromium"
STUB = "/tmp/nssstub"
SYS_LIBS = ["libc.so.6", "libm.so.6", "libpthread.so.0", "libdl.so.2", "libexpat.so.1", "libgcc_s.so.1"]
SKIP_PREFIX = ("_ITM", "__gmon", "__libc_stack", "__tls_get", "__gcov")


def run(cmd, check=True, **kw):
    print("  $", " ".join(cmd) if isinstance(cmd, list) else cmd)
    r = subprocess.run(cmd, shell=isinstance(cmd, str), capture_output=True, text=True, **kw)
    if check and r.returncode != 0:
        sys.stderr.write(r.stdout[-2000:] + r.stderr[-2000:])
        raise SystemExit(f"провал: {cmd}")
    return r


def step_pip():
    print("[1/5] pip-пакеты (--user)")
    run([sys.executable, "-m", "pip", "install", "--user", "--break-system-packages", "--quiet",
         "playwright", "Pillow", "numpy"])
    if os.path.isdir(SITE) and SITE not in os.environ.get("PYTHONPATH", ""):
        print(f"  ! добавьте в окружение: export PYTHONPATH={SITE}")


def step_chromium():
    print("[2/5] Chromium из npm (@sparticuz/chromium)")
    if os.path.exists(CHROME) and os.access(CHROME, os.X_OK):
        print("  уже распакован:", CHROME)
        return
    run("mkdir -p /tmp/pw && cd /tmp/pw && npm init -y >/dev/null && npm i @sparticuz/chromium@158.0.0")
    with open("/tmp/pw/get.mjs", "w") as f:
        f.write("import c from '@sparticuz/chromium';\nconsole.log(await c.executablePath());\n")
    run("cd /tmp/pw && node get.mjs")
    if not os.path.exists(CHROME):
        raise SystemExit("chromium не распаковался")


def _parse(path):
    """(undef: {name@ver: bind}, defined: set(name))"""
    out = subprocess.run(["readelf", "-sW", "--dyn-syms", path], capture_output=True, text=True).stdout
    und, deft = {}, set()
    for line in out.splitlines():
        p = line.split()
        if len(p) < 8:
            continue
        nm, bind, ndx = p[7], p[4], p[6]
        if ndx == "UND":
            und[nm] = bind
        elif bind in ("GLOBAL", "WEAK"):
            deft.add(nm.split("@")[0])
    return und, deft


def step_stubs():
    print("[3/5] заглушки libnspr4/libnss3/libnssutil3")
    und, _ = _parse(CHROME)
    have = set()
    for lib in SYS_LIBS:
        for base in ("/lib/x86_64-linux-gnu/", "/usr/lib/x86_64-linux-gnu/"):
            try:
                _, d = _parse(base + lib)
                have |= d
                break
            except Exception:
                pass
    sym, vers = [], collections.defaultdict(list)
    for full, bind in und.items():
        name, _, ver = full.partition("@")
        if name in have or name.startswith(SKIP_PREFIX) or bind == "WEAK":
            continue
        sym.append((name, ver))
        if ver:
            vers[ver].append(name)
    print(f"  символов под заглушку: {len(sym)} в {len(vers)} версиях")
    os.makedirs(STUB, exist_ok=True)
    with open(f"{STUB}/stub.c", "w") as f:
        f.write("#include <stddef.h>\n" + "\n".join(f"long {n}(void) {{ return 0; }}" for n, _ in sym) + "\n")
    with open(f"{STUB}/stub.map", "w") as f:
        f.write("\n".join(f"{v} {{\n  global:\n" + "".join(f"    {n};\n" for n in ns) + "};\n"
                          for v, ns in vers.items()))
    run(f"cd {STUB} && gcc -shared -fPIC -O1 -o libnss3.so stub.c -Wl,--version-script=stub.map")
    run(f"cd {STUB} && cp libnss3.so libnssutil3.so && cp libnss3.so libnspr4.so")
    run("sudo mkdir -p /usr/local/lib/nssstub")
    run(f"sudo cp {STUB}/libnss3.so {STUB}/libnssutil3.so {STUB}/libnspr4.so /usr/local/lib/nssstub/")
    run("echo /usr/local/lib/nssstub | sudo tee /etc/ld.so.conf.d/nssstub.conf >/dev/null")
    run("sudo /sbin/ldconfig")
    r = run([CHROME, "--version"], check=False)
    print("  ", (r.stdout or r.stderr).strip() or "версия не ответила")


def pw_revisions():
    """Ревизии браузеров берём из browsers.json самого пакета playwright.

    Захардкоженные номера отстают при каждом `pip install playwright` (1255 → 1259),
    и симлинки оказываются в каталогах, которые Playwright уже не ищет.
    """
    import json
    import playwright as _pw
    path = os.path.join(os.path.dirname(_pw.__file__), "driver", "package", "browsers.json")
    with open(path) as f:
        data = json.load(f)
    return {b["name"]: b["revision"] for b in data["browsers"]}


def step_playwright_paths():
    print("[4/5] каталоги браузера в кэше Playwright (симлинки)")
    rev = pw_revisions()
    print("   ревизии из browsers.json:", rev.get("chromium"), rev.get("chromium-headless-shell"))
    for rev_dir, sub, exe in (
        (f"chromium-{rev['chromium']}", "chrome-linux64", "chrome"),
        (f"chromium_headless_shell-{rev['chromium-headless-shell']}",
         "chrome-headless-shell-linux64", "chrome-headless-shell"),
    ):
        d = os.path.join(PW, rev_dir, sub)
        os.makedirs(d, exist_ok=True)
        link = os.path.join(d, exe)
        if os.path.islink(link) or os.path.exists(link):
            os.unlink(link)
        os.symlink(CHROME, link)
        print("  ", link, "->", CHROME)


def step_verify():
    print("[5/5] проверка WebGL2 через штатный launch()")
    with open("/tmp/_webgl_probe.html", "w") as f:
        f.write("<html><body><h1 id=h>x</h1><canvas id=c></canvas><script>"
                "const g=document.getElementById('c').getContext('webgl2');"
                "document.getElementById('h').textContent=g?'WEBGL_OK '+g.getParameter(g.VERSION):'NO_WEBGL';"
                "</script></body></html>")
    code = textwrap.dedent("""
        import asyncio
        from playwright.async_api import async_playwright
        async def main():
            async with async_playwright() as p:
                b = await p.chromium.launch(args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
                pg = await b.new_page(); await pg.goto("file:///tmp/_webgl_probe.html")
                print("  ", await pg.inner_text("#h")); await b.close()
        asyncio.run(main())
    """)
    env = dict(os.environ, PYTHONPATH=SITE + ":" + os.environ.get("PYTHONPATH", ""))
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env)
    out = (r.stdout + r.stderr).strip()
    print(out[-500:])
    if "WEBGL_OK" not in out:
        raise SystemExit("WebGL не поднялся — см. HANDOFF §Окружение")


def main():
    if not os.path.exists(CHROME):
        step_pip()
        step_chromium()
        step_stubs()
    step_playwright_paths()
    step_verify()
    print("\nготово. Перед QA: export PYTHONPATH=" + SITE)


if __name__ == "__main__":
    main()
