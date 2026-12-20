# Toolchain Hermes InstaBox

Mesin ini SUDAH punya browser dan pembuat APK. Jangan bilang tidak bisa install/build sebelum cek terminal.

## Browser
- Chromium: `/usr/bin/chromium` (config Hermes `browser.executable_path` sudah menunjuk ke sini)
- Tes: `chromium --headless --no-sandbox --disable-gpu --dump-dom https://example.com`

## Build APK
- JDK 21: `java`, `javac`
- Kotlin 2.0.21: `kotlinc` (/data/toolchain/kotlin)
- Gradle 8.7: `gradle` (/data/toolchain/gradle), GRADLE_USER_HOME=/data/.gradle
- Android SDK: /data/toolchain/android-sdk
  - platform android-34, build-tools 34.0.0, platform-tools
  - `aapt2`, `d8`, `apksigner`, `zipalign`, `adb`, `sdkmanager` ada di PATH
- Env: `source ~/.android-env.sh` (ANDROID_HOME, ANDROID_SDK_ROOT, PATH)
- Resep manual APK: kotlinc -include-runtime → d8 --lib android.jar → aapt2 link --min-sdk-version 26 --target-sdk-version 34 → zip classes.dex ke APK root → zipalign → apksigner
- Smoke test terbukti: /data/work/smoke-apk/smoke.apk (1.6 MB, signed, sdk 26/target 34)
- Script: ~/smoke-apk.sh, ~/install-apk-tools.sh, source lengkap di repo hermesinstabox
