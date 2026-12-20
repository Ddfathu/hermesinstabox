#!/usr/bin/env bash
set -euo pipefail
export HOME=/data/home
TC=/data/toolchain
mkdir -p "$TC" "$HOME/.local/bin" /data/.gradle
cd "$TC"

if [ ! -x "$TC/kotlin/bin/kotlinc" ]; then
  curl -fsSL -o kotlin.zip "https://github.com/JetBrains/kotlin/releases/download/v2.0.21/kotlin-compiler-2.0.21.zip"
  unzip -q -o kotlin.zip
  rm -rf kotlin && mv kotlinc kotlin && rm kotlin.zip
fi

if [ ! -x "$TC/gradle/bin/gradle" ]; then
  curl -fsSL -o gradle.zip "https://services.gradle.org/distributions/gradle-8.7-bin.zip"
  unzip -q -o gradle.zip
  rm -rf gradle && mv gradle-8.7 gradle && rm gradle.zip
fi

export ANDROID_HOME="$TC/android-sdk" ANDROID_SDK_ROOT="$TC/android-sdk"
if [ ! -x "$ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager" ]; then
  mkdir -p "$ANDROID_HOME/cmdline-tools"
  curl -fsSL -o cmdtools.zip "https://dl.google.com/android/repository/commandlinetools-linux-11076708_latest.zip"
  unzip -q -o cmdtools.zip -d "$ANDROID_HOME/cmdline-tools"
  rm -rf "$ANDROID_HOME/cmdline-tools/latest"
  mv "$ANDROID_HOME/cmdline-tools/cmdline-tools" "$ANDROID_HOME/cmdline-tools/latest"
  rm cmdtools.zip
fi
yes | "$ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager" --licenses >/dev/null 2>&1 || true
"$ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager" "platforms;android-34" "build-tools;34.0.0" "platform-tools"

for b in "$TC/kotlin/bin/kotlinc" "$TC/gradle/bin/gradle" "$ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager" "$ANDROID_HOME/platform-tools/adb" "$ANDROID_HOME/build-tools/34.0.0/aapt2" "$ANDROID_HOME/build-tools/34.0.0/d8" "$ANDROID_HOME/build-tools/34.0.0/apksigner" "$ANDROID_HOME/build-tools/34.0.0/zipalign"; do
  ln -sf "$b" "$HOME/.local/bin/$(basename "$b")"
done

cat > "$HOME/.android-env.sh" <<'EOF'
export ANDROID_HOME=/data/toolchain/android-sdk
export ANDROID_SDK_ROOT=/data/toolchain/android-sdk
export GRADLE_USER_HOME=/data/.gradle
export PATH="/data/home/.local/bin:/data/toolchain/kotlin/bin:/data/toolchain/gradle/bin:/data/toolchain/android-sdk/cmdline-tools/latest/bin:/data/toolchain/android-sdk/build-tools/34.0.0:/data/toolchain/android-sdk/platform-tools:$PATH"
EOF
grep -q android-env "$HOME/.bashrc" 2>/dev/null || echo 'source ~/.android-env.sh' >> "$HOME/.bashrc"

export PATH="$HOME/.local/bin:$PATH"
echo "=== VERSIONS ==="
java -version 2>&1 | head -1
kotlinc -version 2>&1 | head -1
gradle --version --no-daemon 2>/dev/null | grep -E '^Gradle'
aapt2 version
adb version | head -1
ls "$ANDROID_HOME/platforms/android-34/android.jar"
echo "=== APK TOOLS OK ==="
