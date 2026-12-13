#!/bin/bash
# Standalone instrumentation, run only on a disposable emulator with a test release.
set -eu
cd "$(dirname "$0")/../.."
: "${ANDROID_HOME:?Set ANDROID_HOME}"
export PATH="$ANDROID_HOME/build-tools/35.0.0:$PATH"
sdk="$ANDROID_HOME/platforms/android-36/android.jar"
app=app/build/intermediates/javac/release/compileReleaseJavaWithJavac/classes
work=build/engine-smoke
mkdir -p "$work/classes"
javac --release 17 -encoding UTF-8 -classpath "$sdk:$app" -d "$work/classes" tests/device/EngineSmoke.java
d8 --min-api 26 --lib "$sdk" --classpath "$app" --output "$work" "$work"/classes/com/redouane/elmoukhtatifi/*.class
aapt2 link -I "$sdk" -o "$work/base.apk" --manifest tests/device/AndroidManifest.xml
(cd "$work" && zip -q base.apk classes.dex && zipalign -f 4 base.apk smoke-unsigned.apk)
