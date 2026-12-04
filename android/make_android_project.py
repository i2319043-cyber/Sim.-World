#!/usr/bin/env python3
# Собирает Android-проект вокруг evolution_sim_v6.html (APK собирается в CI, см. ниже).
#
# Зачем скрипт: APK = (1) один HTML-файл игры внутри assets, (2) минимальный
# Java-активити с WebView, (3) манифест, (4) иконки. Всё это детерминированно
# генерируется из репозитория, поэтому проект не хранится в git вручную, а
# пересобирается при каждой сборке APK.
#
# Запуск:  python3 android/make_android_project.py
# Итог:    android/app/build/apk-src/  (исходники для gradle)
#
# Сборку .apk делает GitHub Actions (.github/workflows/apk.yml), потому что в
# песочнице нет JDK и Android SDK.
import io, os, re, shutil, struct, zlib, sys, hashlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AND = os.path.join(ROOT, "android")
OUT = os.path.join(AND, "app", "build", "apk-src")
HTML = os.path.join(ROOT, "evolution_sim_v6.html")

PKG = "fi.simworld.evolution"
LABEL = "Эволюция мира"
VERSION_CODE = int(os.environ.get("VERSION_CODE", "34"))
VERSION_NAME = os.environ.get("VERSION_NAME", "1.0.0")


def rd(path):
    return io.open(path, encoding="utf-8").read()


def wr(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    io.open(path, "w", encoding="utf-8").write(text)
    print("  +", os.path.relpath(path, ROOT))


def png(w, h, rgba_fn):
    """Минимальный PNG без сторонних библиотек (RGBA, 8 бит)."""
    raw = b""
    for y in range(h):
        raw += b"\x00"
        for x in range(w):
            raw += bytes(rgba_fn(x, y, w, h))

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9))
            + chunk(b"IEND", b""))


def icon_rgba(x, y, w, h):
    """Иконка: небо сверху, море снизу, зелёный остров посередине."""
    fx, fy = x / w, y / h
    if fy < 0.52:                       # небо
        t = fy / 0.52
        return (int(96 + 90 * t), int(150 + 70 * t), int(205 + 30 * t), 255)
    if fy > 0.70:                       # море
        t = (fy - 0.70) / 0.30
        return (int(40 - 18 * t), int(105 - 47 * t), int(150 - 60 * t), 255)
    # остров — эллипс
    cx, cy, rx, ry = 0.5, 0.62, 0.34, 0.17
    d = ((fx - cx) / rx) ** 2 + ((fy - cy) / ry) ** 2
    if d <= 1.0:
        shade = 1.0 - d * 0.35
        return (int(78 * shade), int(140 * shade), int(58 * shade), 255)
    t = (fy - 0.52) / 0.18
    return (int(96 + 40 * t), int(150 + 20 * t), int(205 - 40 * t), 255)


def main():
    if not os.path.exists(HTML):
        sys.exit(f"нет {HTML} — сначала python3 v6build/build_v6.py")
    html = rd(HTML)
    if "three.js r161" not in html:
        sys.exit("сборка без three.js — похоже, передан не тот файл")

    if os.path.isdir(OUT):
        shutil.rmtree(OUT)

    # ---------- assets ----------
    assets = os.path.join(OUT, "app", "src", "main", "assets")
    os.makedirs(assets, exist_ok=True)
    shutil.copyfile(HTML, os.path.join(assets, "index.html"))
    print(f"  + assets/index.html ({os.path.getsize(HTML)/1024:.0f} КБ, "
          f"md5 {hashlib.md5(open(HTML,'rb').read()).hexdigest()})")

    # ---------- java ----------
    wr(os.path.join(OUT, "app", "src", "main", "java", *PKG.split("."), "MainActivity.java"), r'''
package fi.simworld.evolution;

import android.annotation.SuppressLint;
import android.os.Build;
import android.os.Bundle;
import android.view.View;
import android.view.WindowManager;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.widget.FrameLayout;

/**
 * Единственный экран приложения: WebView во весь экран с игрой из assets/index.html.
 *
 * Почему WebView, а не Canvas: игра целиком написана на HTML+Canvas+three.js
 * (один файл, офлайн, все спрайты вшиты data-URI). WebView исполняет её как есть,
 * без переписывания логики, и сохраняет localStorage (сейвы мира) между запусками.
 */
public class MainActivity extends android.app.Activity {
    private WebView web;

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        requestWindowFeature(android.view.Window.FEATURE_NO_TITLE);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);

        web = new WebView(this);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);            // localStorage: сейвы и настройки
        s.setDatabaseEnabled(true);
        s.setAllowFileAccess(true);
        s.setAllowContentAccess(true);
        s.setCacheMode(WebSettings.LOAD_NO_CACHE);
        s.setMediaPlaybackRequiresUserGesture(false);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.LOLLIPOP) {
            s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        }
        // Офлайн-игра: всё, что не file://, — игнорируем (в т.ч. cdn.tailwindcss.com).
        // В игре есть вшитый style#twFallback, поэтому внешний CSS не нужен.
        web.setWebViewClient(new android.webkit.WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, String url) {
                return !url.startsWith("file://");
            }
        });
        web.setWebChromeClient(new WebChromeClient());

        FrameLayout root = new FrameLayout(this);
        root.setLayoutParams(new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));
        root.addView(web, new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));
        setContentView(root);

        web.loadUrl("file:///android_asset/index.html");
    }

    @Override
    protected void onPause() {
        super.onPause();
        if (web != null) web.onPause();
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (web != null) web.onResume();
    }

    @Override
    public void onBackPressed() {
        // Назад = свернуть приложение; выходить без подтверждения при долгой игре нельзя.
        moveTaskToBack(true);
    }
}
''')

    # ---------- manifest ----------
    wr(os.path.join(OUT, "app", "src", "main", "AndroidManifest.xml"), f'''<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    package="{PKG}">

    <uses-permission android:name="android.permission.VIBRATE" />

    <!-- Игра полностью офлайн: интернет-разрешение НЕ запрашивается.
         Ориентация fullSensor: игра сама подстраивает HUD и камеру под ширину
         (в v6 есть ветки max-width:767px и window.innerWidth < 768), поэтому
         поворот не блокируем. -->
    <application
        android:allowBackup="true"
        android:icon="@mipmap/ic_launcher"
        android:label="@string/app_name"
        android:hardwareAccelerated="true"
        android:supportsRtl="false"
        android:theme="@style/AppTheme">

        <activity
            android:name=".MainActivity"
            android:configChanges="orientation|screenSize|screenLayout|keyboardHidden|smallestScreenSize"
            android:exported="true"
            android:launchMode="singleTask"
            android:screenOrientation="fullSensor">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>
    </application>
</manifest>
''')

    # ---------- resources ----------
    wr(os.path.join(OUT, "app", "src", "main", "res", "values", "strings.xml"),
       f'<?xml version="1.0" encoding="utf-8"?>\n<resources>\n    <string name="app_name">{LABEL}</string>\n</resources>\n')

    wr(os.path.join(OUT, "app", "src", "main", "res", "values", "styles.xml"), '''<?xml version="1.0" encoding="utf-8"?>
<resources>
    <style name="AppTheme" parent="@android:style/Theme.NoTitleBar.Fullscreen">
        <item name="android:windowBackground">#0b1b2e</item>
        <item name="android:windowNoTitle">true</item>
        <item name="android:windowFullscreen">true</item>
    </style>
</resources>
''')

    # иконки: 48..192 px (mipmap-mdpi..xxxhdpi) + адаптивная (v26)
    dens = {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}
    for d, px in dens.items():
        p = os.path.join(OUT, "app", "src", "main", "res", f"mipmap-{d}", "ic_launcher.png")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(png(px, px, icon_rgba))
        print("  +", os.path.relpath(p, ROOT), f"({px}px)")

    # ---------- gradle ----------
    wr(os.path.join(OUT, "settings.gradle"), f'''pluginManagement {{
    repositories {{ google(); mavenCentral(); gradlePluginPortal() }}
}}
dependencyResolutionManagement {{
    repositories {{ google(); mavenCentral() }}
}}
rootProject.name = "EvolutionSimWorld"
include ':app'
''')

    wr(os.path.join(OUT, "build.gradle"), '''// Корневой build.gradle: только плагины, без кода.
plugins {
    id 'com.android.application' version '8.5.2' apply false
}
''')

    wr(os.path.join(OUT, "gradle.properties"), '''org.gradle.jvmargs=-Xmx2048m
android.nonTransitiveRClass=true
''')

    wr(os.path.join(OUT, "app", "build.gradle"), f'''plugins {{ id 'com.android.application' }}

android {{
    namespace '{PKG}'
    compileSdk 34

    defaultConfig {{
        applicationId "{PKG}"
        minSdk 23                 // WebView с ES6 и WebGL2 стабилен с Android 6
        targetSdk 34
        versionCode {VERSION_CODE}
        versionName "{VERSION_NAME}"
    }}

    buildTypes {{
        release {{
            minifyEnabled false    // JS внутри assets не минифицируется, R8 не нужен
            // Подпись подключается ниже, только если keystore реально существует
            if (signingConfigs.findByName("release") != null) {{
                signingConfig signingConfigs.release
            }}
        }}
        debug {{
            applicationIdSuffix ".debug"
        }}
    }}

    signingConfigs {{
        // Окружение не задано (например, Android Studio без ключа) — конфигурация
        // не создаётся вообще, иначе AGP падает на несуществующем файле.
        if (System.getenv("KS_FILE") != null && file(System.getenv("KS_FILE")).exists()) {{
            release {{
                storeFile file(System.getenv("KS_FILE"))
                storePassword System.getenv("KS_PASS") ?: ""
                keyAlias System.getenv("KS_ALIAS") ?: "evolution"
                keyPassword System.getenv("KS_PASS") ?: ""
                storeType "PKCS12"
            }}
        }}
    }}

    packagingOptions {{
        // Игра — один большой файл в assets; сжатие в APK включено по умолчанию
        resources {{ excludes += ['META-INF/*'] }}
    }}

    compileOptions {{
        sourceCompatibility JavaVersion.VERSION_17
        targetCompatibility JavaVersion.VERSION_17
    }}
}}

// Зависимостей нет: приложение — одно Activity на системном android.app.Activity.
// Поэтому сборка не требует Maven-репозиториев (см. CI: aapt2 + javac + d8).
''')

    # gradle wrapper без бинарника: gradle в CI ставится через gradle/actions/setup-gradle
    wr(os.path.join(OUT, "README.md"), f'''# Android-проект (генерируется автоматически)

Не редактировать: пересобирается `python3 android/make_android_project.py`.

* `app/src/main/assets/index.html` — вся игра (`evolution_sim_v6.html`, md5 {hashlib.md5(open(HTML,'rb').read()).hexdigest()})
* `app/src/main/java/{PKG.replace('.', '/')}/MainActivity.java` — WebView во весь экран
* иконки и ресурсы — сгенерированы скриптом (PNG без сторонних библиотек)

Сборка APK: `.github/workflows/apk.yml` (нужны JDK и Android SDK).
Подпись: `android/keystore/evolution.p12`, alias `evolution`, пароль в CI-переменной.
''')
    print("\nпроект готов:", os.path.relpath(OUT, ROOT))


if __name__ == "__main__":
    main()
