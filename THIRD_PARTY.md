# الإسناد والأصول — REDOUANE EL MOUKHTATIFI

تغطي [MIT](LICENSE) شيفرة المشروع الأصلية. الأصول التالية تحتفظ بشروطها الخاصة؛ ملفات الرخص مضمّنة بجانبها داخل `agent/web/assets/`:

- **Lucide**: مجموعة فرعية من الأيقونات بصيغة SVG، مأخوذة من `lucide-static` 0.577.0. [نص الرخصة ISC وإسناد Feather/MIT](agent/web/assets/lucide-license.txt). لا يتطلب التشغيل تثبيت npm.
- **Inter**: ملف WOFF2 لاتيني متغيّر، عبر Fontsource. [SIL Open Font License 1.1](agent/web/assets/inter-OFL.txt).
- **Noto Sans Arabic**: ملف WOFF2 عربي متغيّر، عبر Fontsource. [SIL Open Font License 1.1](agent/web/assets/noto-sans-arabic-OFL.txt).
- `brand.svg` رسم متّجهي خاص بهذا المشروع. `orb.webp` أصل بصري مولَّد للمشروع بالذكاء الاصطناعي ثم عولجت خلفيته. صور `docs/images/` لقطات من الواجهة الفعلية وليست نماذج تصميم خارجية.

لا يتضمّن المستودع Ollama أو أوزان Qwen أو مفاتيح وصول. راجع تراخيص النموذج الذي تختاره قبل إعادة توزيعه. يبقى محتوى ويكيبيديا والواجهات الخارجية ملكًا لأصحابه حسب تراخيصهم؛ احتفظ بروابط المصادر عند إعادة استخدام المقتطفات. أسماء الخدمات تشير إلى التوافق التقني وليست إقرارًا بالرعاية أو الشراكة.

## تطبيق Android

- [Chaquopy](https://chaquo.com/chaquopy/) 17.2.0 وCPython 3.13.16 والتبعيات الأصلية: [النصوص والإسناد داخل الحزمة](android/app/src/main/assets/licenses/NOTICES.txt). يحتفظ Gradle Wrapper بترخيص Apache داخل ملف JAR الخاص به.
- إصدارات Python المحدّدة في [قائمة الهاتف](android/requirements.txt)، وملفاتها من PyPI و[فهرس حزم Android الخاص بـFlet](https://pypi.flet.dev/pydantic-core/) مع [بصمات الملفات](android/wheels.lock). تُحزم ملفات الرخص الأصلية في `assets/chaquopy/requirements-common.imy` داخل APK.
