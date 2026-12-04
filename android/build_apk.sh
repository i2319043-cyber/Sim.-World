#!/usr/bin/env bash
# Сборка APK вокруг evolution_sim_v6.html напрямую инструментами Android SDK:
#   aapt2 compile → aapt2 link (+R.java, assets) → javac → d8 → zip → zipalign → apksigner
#
# Без Gradle и без Maven: приложение — одно Activity без зависимостей, поэтому
# качать ничего не нужно. Игра лежит в assets и работает офлайн.
#
# Требуется: JDK 17, Android SDK с platforms/android-34 и build-tools/34.0.0.
# Использование:  bash android/build_apk.sh [выходная-папка]
#
# Почему -source 8 и -bootclasspath: android.jar — это байткод Java 8, и он
# должен подменять JDK-классы (java.*, android.*), иначе компилятор берёт
# java.lang.* из JDK 17 и смешивает их с Android-классами.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUTDIR="${1:-$ROOT/out}"
SRC="$ROOT/android/app/build/apk-src/app/src/main"
W="$ROOT/android/app/build/out"
API=34
BT_VER=34.0.0

log() { echo -e "\n=== $* ==="; }

# В CI: при падении показываем причину в аннотации — её видно через API checks,
# даже когда сами логи прогона скачать нельзя.
fail_annotation() {
  local rc=$?
  if [ $rc -ne 0 ]; then
    local msg="шаг упал (rc=$rc) на строке $1"
    echo "::error title=build_apk.sh::$msg"
    for f in /tmp/apk_*.log; do
      [ -f "$f" ] || continue
      echo "--- $f (последние строки)"
      tail -25 "$f" | while IFS= read -r line; do
        echo "::error::$(echo "$line" | tr -d '\r' | cut -c1-900)"
      done
    done
  fi
  exit $rc
}
trap 'fail_annotation $LINENO' ERR

SDK="${ANDROID_SDK_ROOT:-${ANDROID_HOME:-/usr/local/lib/android/sdk}}"
export ANDROID_SDK_ROOT="$SDK"
JAR="$SDK/platforms/android-$API/android.jar"
BT="$SDK/build-tools/$BT_VER"
[ -f "$JAR" ] || { echo "нет android.jar: $JAR"; exit 1; }
[ -x "$BT/aapt2" ] || { echo "нет aapt2: $BT/aapt2"; exit 1; }
echo "SDK: $SDK"

log "1. Генерация проекта"
python3 "$ROOT/android/make_android_project.py"
md5sum "$SRC/assets/index.html"
grep -q "three.js r161" "$SRC/assets/index.html" || { echo "index.html не похож на v6"; exit 1; }

rm -rf "$W"; mkdir -p "$W/res" "$W/gen" "$W/classes" "$W/dex" "$OUTDIR"

log "2. aapt2 compile (ресурсы)"
"$BT/aapt2" compile --dir "$SRC/res" -o "$W/res/resources.zip" 2>&1 | tee /tmp/apk_aapt2.log

log "3. aapt2 link (манифест + assets -> base.apk, R.java)"
"$BT/aapt2" link \
  -o "$W/base.apk" \
  -I "$JAR" \
  --manifest "$SRC/AndroidManifest.xml" \
  --java "$W/gen" \
  --min-sdk-version 23 --target-sdk-version 34 \
  -A "$SRC/assets" \
  --version-code 34 --version-name 1.0.0 \
  "$W/res/resources.zip" 2>&1 | tee /tmp/apk_aapt2link.log
unzip -l "$W/base.apk" | grep -E "assets/index.html|AndroidManifest" || true

log "4. javac (Java 8 байткод поверх android.jar)"
find "$W/gen" "$SRC/java" -name '*.java' -print > /tmp/apk_sources.txt
cat /tmp/apk_sources.txt
javac -source 8 -target 8 -nowarn -Xlint:-options \
  -bootclasspath "$JAR" \
  -d "$W/classes" \
  @/tmp/apk_sources.txt 2>&1 | tee /tmp/apk_javac.log
find "$W/classes" -name '*.class'

log "5. d8 (dex)"
find "$W/classes" -name '*.class' -print > /tmp/apk_classes.txt
"$BT/d8" --lib "$JAR" --min-api 23 --output "$W/dex" \
  @/tmp/apk_classes.txt 2>&1 | tee /tmp/apk_d8.log
ls -la "$W/dex"

log "6. Упаковка classes.dex в APK"
cp "$W/base.apk" "$W/unsigned.apk"
cp "$W/dex/classes.dex" "$W/classes.dex"
( cd "$W" && zip -q -X unsigned.apk classes.dex )
unzip -l "$W/unsigned.apk" | grep -E "classes.dex|index.html"

log "7. zipalign"
"$BT/zipalign" -p -f 4 "$W/unsigned.apk" "$W/aligned.apk" 2>&1 | tee /tmp/apk_align.log

log "8. Подпись"
KS="$ROOT/android/keystore/evolution.p12"
KS_PASS="${KS_PASS:-evosim2026}"
"$BT/apksigner" sign \
  --ks "$KS" --ks-pass "pass:$KS_PASS" \
  --ks-key-alias evolution --key-pass "pass:$KS_PASS" \
  --min-sdk-version 23 \
  --out "$OUTDIR/evolution-world.apk" "$W/aligned.apk" 2>&1 | tee /tmp/apk_sign.log

log "9. Проверка подписи"
"$BT/apksigner" verify --verbose --print-certs "$OUTDIR/evolution-world.apk" 2>&1 | tee /tmp/apk_verify.log

log "10. Проверка содержимого"
APK="$OUTDIR/evolution-world.apk"
unzip -l "$APK" | grep -E "assets/index.html|classes.dex|AndroidManifest.xml|ic_launcher"
"$BT/aapt2" dump badging "$APK" | head -8
unzip -p "$APK" assets/index.html > /tmp/in_apk.html
cmp /tmp/in_apk.html "$SRC/assets/index.html"
echo "index.html внутри APK == evolution_sim_v6.html"
md5sum /tmp/in_apk.html
ls -la "$OUTDIR"
echo
echo "ГОТОВО: $OUTDIR/evolution-world.apk"
