# بناء إصدار Android | REDOUANE EL MOUKHTATIFI

## المكوّنات

- `app/src/main/java/com/redouane/elmoukhtatifi/`: نشاط Android، شاشة `LightChat` أصلية للأنظمة ذات WebView قديم أو غائب، إدارة وضعَي المظهر وحواف الشاشة والرجوع، مخزن مفتاح المزوّد، فتح وحفظ المستندات، وتوصيل المحرّك.
- `app/src/main/python/rem_mobile.py`: محوّل مستقل يستدعي تطبيق FastAPI داخل العملية بواسطة `httpx.ASGITransport` ويحتفظ بحلقة `asyncio` واحدة ومجلد SQLite خاص. لا يستدعي Uvicorn ولا يربط منفذًا. العنوان الداخلي في النقل هو هوية طلب داخل الذاكرة، وليس وجهة شبكة.
- `app/src/main/assets/`: نقطة بدء الهاتف وطبقة `WebMessagePort`. تُضمّ ملفات الويب من `../agent/web` وكود Python المشترك من `../agent` وقت البناء، لذا يجب الاحتفاظ بالهيكل الكامل. لا تعتمد الواجهة على CDN أو خادم خارجي.
- `wheels.lock`: روابط وبصمات 18 حزمة wheel (بما فيها ملفان معماريان لـ`pydantic-core`). يتحقق `wheels.py` منها ويوفّرها لـpip محليًا بخياري `--no-index` و`--no-deps`. يعتمد Android زوج `pydantic 2.14.3` و`pydantic-core 2.50.4` لوجود ملفات ثنائية متوافقة مع CPython 3.13 على المعماريتين. لا تثبّت تبعيات `pyproject.toml` المكتبية داخل APK.

## البيئة

استخدم JDK 17 أو 21 وPython 3.13 على جهاز البناء، وAndroid SDK مع `platforms;android-36` و`build-tools;35.0.0` و`platform-tools`. يتضمن المشروع Gradle Wrapper 8.13 مع بصمة التوزيعة، وAndroid Gradle Plugin 8.13.2 وChaquopy 17.2.0. لا يلزم NDK عند استخدام الحزم المرفقة في القفل. يلزم اتصال أثناء أول بناء لجلب المكوّنات من المصادر المثبتة الإصدارات.

افتح **المجلد `android/`** في Android Studio من داخل المشروع الكامل، أو من الطرفية داخل `android/` شغّل:

```bash
# أضف هذا المسار إلى البيئة بما يناسب مكان SDK على جهازك.
export ANDROID_HOME="$HOME/Android/Sdk"
export REM_BUILD_PYTHON="$(command -v python3.13)"
chmod +x gradlew
./gradlew --no-daemon :app:assembleDebug
```

في Windows اضبط `REM_BUILD_PYTHON` على المسار الكامل لملف `python.exe` الخاص بإصدار 3.13 واستخدم `gradlew.bat` بدل `./gradlew`. لا تحفظ هذا المسار في المستودع. للتحقق عبر USB/محاكي مصرح به، تأكد من هوية الجهاز أولًا باستخدام `adb devices`، ثم `adb install -r app/build/outputs/apk/debug/app-debug.apk` على جهاز الاختبار الوحيد. يضاف `.debug` إلى معرّف حزمة الاختبار حتى لا يكتب فوق نسخة الإصدار.

## إصدار خاص بك

```bash
./gradlew --no-daemon :app:lintRelease :app:assembleRelease
```

الملف `app/build/outputs/apk/release/app-release-unsigned.apk` ناتج **غير موقّع**. يجب توقيعه قبل التثبيت. من Android Studio استخدم **Build → Generate Signed Bundle / APK → APK**. أو استخدم الأدوات التالية في بيئة موثوقة. أنشئ المخزن **مرة واحدة** واحفظ المفتاح وكلمات المرور خارج مجلد المشروع في مكان آمن. الأدوات تطلب كلمة المرور تفاعليًا؛ لا تكتبها في المصدر أو سطر الأوامر.

```bash
keytool -genkeypair -keystore "$HOME/rem-release.p12" -storetype PKCS12 \
  -alias rem-release -keyalg RSA -keysize 3072 -validity 10000
TOOLS="$ANDROID_HOME/build-tools/35.0.0"
APK="app/build/outputs/apk/release/app-release-unsigned.apk"
"$TOOLS/zipalign" -c -P 16 4 "$APK"
"$TOOLS/apksigner" sign --ks "$HOME/rem-release.p12" --ks-key-alias rem-release \
  --out redouane-android.apk "$APK"
"$TOOLS/apksigner" verify --verbose --print-certs redouane-android.apk
```

يرتبط تحديث التطبيق بحزمة `com.redouane.elmoukhtatifi` وتوقيعها. ارفع `versionCode` عند نشر إصدار تالٍ. لا تعِد توزيع مفتاح التوقيع مع APK أو مع كود المصدر. تحقّق من متطلبات المتجر وسياسة الخصوصية وحقوق النماذج قبل نشر أي إصدار عام. بناء APK لا ينشره.

## إعادة الفحوص

من جذر المشروع، ضمن بيئة اختبار نظيفة بـPython 3.13:

```bash
python3.13 -m venv .venv-phone
. .venv-phone/bin/activate
python -m pip install -r android/requirements.txt pytest playwright
python -m playwright install --only-shell chromium
export PYTHONPATH=".:android/app/src/main/python"
python -m pytest -q android/tests/test_mobile.py
python android/tests/ui_checks.py --apk android/app/build/outputs/apk/release/app-release-unsigned.apk
```

تُستخدم هنا حزم المضيف للتحقق من المنطق، ولا تُنسخ ملفات Linux إلى APK. يقرأ فحص الواجهة موارد APK نفسها ويربطها بالمحرّك الفعلي على المضيف. يحاكي جسر المنصة واختيار الملفات؛ لا يحلّ محل تثبيت الحزمة واختبارها على Android. يختبر `tests/` في الجذر إصدار الحاسوب باستخدام اعتمادات `pyproject.toml` في بيئة منفصلة.

### فحص الحزمة الموقّعة

من **جذر المستودع**، بعد توقيع ملف الإصدار ووضع أدوات SDK في `PATH`:

```bash
export PATH="$ANDROID_HOME/build-tools/35.0.0:$ANDROID_HOME/platform-tools:$PATH"
python android/tests/verify_apk.py android/redouane-android.apk
```

يفحص هذا السكربت التوقيع والتراصف وصلاحيات الحزمة ومعمارياتها وتطابق الواجهة مع ملفات المصدر، وليس مخرجات `debug`. لا تستعمل `python -O` لأن الفحوص تعتمد على العبارات `assert`. يفحص تحمّل محاذاة 16 KiB في القطاعات القابلة للتحميل، لكن لا يغني عن اختبار هاتف فعلي بحجم الصفحة نفسه.

### اختبار المحرّك المثبّت بصورة مستقلة عن الواجهة

اختبار `tests/device/` اختياري ومعزول عن تطبيق المستخدم. استخدم محاكيًا مؤقتًا فقط مع **مفتاح اختبار خاص**، ولا توزّع حزمة الاختبار. بعد بناء `assembleRelease` وتوقيع الإصدار للاختبار، نفّذ من داخل `android/` على Linux مع JDK و`zip` وأدوات SDK. حدّد رقم المحاكي الصحيح من `adb devices`؛ غيّر المثال `emulator-5554` عند الحاجة.

```bash
./tests/device/build.sh
apksigner sign --ks "$HOME/rem-test.p12" --out build/engine-smoke/smoke.apk \
  build/engine-smoke/smoke-unsigned.apk
AVD=emulator-5554
adb -s "$AVD" install -r redouane-android.apk
adb -s "$AVD" install -r -t build/engine-smoke/smoke.apk
adb -s "$AVD" shell am instrument -w -r \
  com.redouane.elmoukhtatifi.smoke/com.redouane.elmoukhtatifi.EngineSmoke
```

يجب أن يكون الإصدار المختبَر وحزمة الاختبار موقّعين **بالمفتاح التجريبي نفسه**. يختبر البرنامج `AgentEngine` الموجود في الحزمة المثبّتة مع مجلد مؤقت وحساب بالعربية، بلا اتصال بمزوّد أو إدخال أسرار، ثم يعيد قراءة الإجابة. لا تعتمد على نجاح `adb install` وحده؛ ابحث عن `INSTRUMENTATION_RESULT: result=PASS`. لا يشمل ذلك منتقي المستندات أو عرض WebView أو إنشاء مفتاح. احذف المحاكي المؤقت بعد التجربة.
