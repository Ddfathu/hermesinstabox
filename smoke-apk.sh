#!/usr/bin/env bash
set -euo pipefail
export HOME=/data/home
source ~/.android-env.sh
rm -rf /data/work/smoke-apk && mkdir -p /data/work/smoke-apk/src/com/example/smoke
cd /data/work/smoke-apk
cat > AndroidManifest.xml <<'XML'
<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="com.example.smoke">
  <application android:label="Smoke">
    <activity android:name=".MainActivity" android:exported="true">
      <intent-filter><action android:name="android.intent.action.MAIN"/><category android:name="android.intent.category.LAUNCHER"/></intent-filter>
    </activity>
  </application>
</manifest>
XML
cat > src/com/example/smoke/MainActivity.kt <<'KT'
package com.example.smoke
import android.app.Activity
import android.os.Bundle
import android.widget.TextView
class MainActivity : Activity() {
  override fun onCreate(b: Bundle?) { super.onCreate(b); setContentView(TextView(this).apply { text = "Hermes InstaBox APK OK" }) }
}
KT
AJ="$ANDROID_HOME/platforms/android-34/android.jar"
kotlinc -include-runtime -classpath "$AJ" -d classes.jar src/com/example/smoke/MainActivity.kt
mkdir -p dex
d8 --lib "$AJ" --output dex classes.jar
aapt2 link --min-sdk-version 26 --target-sdk-version 34 -I "$AJ" --manifest AndroidManifest.xml -o unsigned.apk
cp dex/classes.dex .
zip -q unsigned.apk classes.dex
zipalign -f 4 unsigned.apk aligned.apk
if [ ! -f debug.keystore ]; then
  keytool -genkeypair -keystore debug.keystore -storepass android -keypass android -alias androiddebugkey -keyalg RSA -keysize 2048 -validity 10000 -dname "CN=Android Debug,O=Android,C=US" >/dev/null 2>&1
fi
apksigner sign --ks debug.keystore --ks-pass pass:android --key-pass pass:android --out smoke.apk aligned.apk
apksigner verify smoke.apk
aapt2 dump badging smoke.apk | head -3
ls -lh smoke.apk
echo "=== SMOKE APK OK ==="
