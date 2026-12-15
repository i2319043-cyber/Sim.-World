#!/usr/bin/env python3
"""Сборка сдаточного архива evolution_v6_lite_33.zip (в корне репозитория).

Состав = как в HANDOFF: игра + v5 + v6build/ + qa/ (скрипты и кадры) + доки.
В архив НЕ попадает art_src/ (~57 МБ) — он лежит отдельным art_src.zip на Диске.
PNG намеренно упаковываются без сжатия (они уже сжаты) — быстрее и без потерь.

Запуск:  python3 v6build/make_release.py
"""
import os, zipfile, hashlib, glob

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "evolution_v6_lite_33.zip")

TOP = ["evolution_sim_v6.html", "evolution_sim_v5.html", "REPORT_v6_3d.md", "HANDOFF.md"]
DIST = ["evolution-world.apk"]   # готовый Android-пакет (dist/), md5 6d72f8cb…
BUILD = ["engine.js", "build_v6.py", "make_release.py", "crimes.js", "factions.js",
         "grudges.js", "debts.js",
         "painted_manifest.js", "people_manifest.js",
         "animals_manifest.js", "splash_uri.txt", "three.min.js", "package.json", "package-lock.json"]
QA_GLOB = ["qa/*.py", "qa/qa_v6_gait.js", "qa/*contact*.png", "qa/v6_epoch_summary.txt", "qa/v6_tree_slopes.txt", "qa/v6_depth_check.txt", "qa/v6_badges_check.txt", "qa/v6_factions_check.txt", "qa/v6_crimes_check.txt",
           "qa/v6_grudges_check.txt", "qa/v6_debts_check.txt", "qa/v6_hud_check.txt"]


def add(z, path, arc):
    comp = zipfile.ZIP_STORED if path.lower().endswith(".png") else zipfile.ZIP_DEFLATED
    z.write(path, arc, compress_type=comp)


def main():
    files = []
    for f in TOP:
        files.append((os.path.join(ROOT, f), f))
    for f in BUILD:
        files.append((os.path.join(ROOT, "v6build", f), "v6build/" + f))
    for pat in QA_GLOB:
        for p in sorted(glob.glob(os.path.join(ROOT, pat))):
            files.append((p, "qa/" + os.path.basename(p)))
    # кадры показа пяти эпох (этап 33) — по паре на эпоху
    for p in sorted(glob.glob(os.path.join(ROOT, "qa", "v6_ep_*.png"))):
        files.append((p, "qa/" + os.path.basename(p)))
    for p in sorted(glob.glob(os.path.join(ROOT, "qa", "v6_s30_*.png"))):
        files.append((p, "qa/" + os.path.basename(p)))
    # Android: скрипт сборки, ключ подписи и готовый APK
    for p in sorted(glob.glob(os.path.join(ROOT, "android", "*.py"))) + \
             sorted(glob.glob(os.path.join(ROOT, "android", "*.sh"))) + \
             sorted(glob.glob(os.path.join(ROOT, "android", "keystore", "*.p12"))):
        files.append((p, "android/" + os.path.relpath(p, os.path.join(ROOT, "android"))))
    for f in DIST:
        files.append((os.path.join(ROOT, "dist", f), "dist/" + f))

    missing = [arc for path, arc in files if not os.path.exists(path)]
    if missing:
        raise SystemExit("нет файлов: " + ", ".join(missing))

    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for path, arc in files:
            add(z, path, arc)

    size = os.path.getsize(OUT)
    print(f"готово: {OUT}")
    print(f"файлов: {len(files)} | {size/1048576:.1f} МБ")
    html = os.path.join(ROOT, "evolution_sim_v6.html")
    print("md5 v6:", hashlib.md5(open(html, "rb").read()).hexdigest(),
          "|", round(os.path.getsize(html) / 1024), "КБ")


if __name__ == "__main__":
    main()
