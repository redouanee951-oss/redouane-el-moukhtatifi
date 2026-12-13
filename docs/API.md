# مرجع HTTP — REDOUANE EL MOUKHTATIFI v1.0.0

تخدم FastAPI واجهة JSON ذات أصل واحد. العقد الدقيق في `agent/core/models.py` والمسارات في `agent/api.py`. عنوان البداية الافتراضي `http://127.0.0.1:8000/api`. لا تُعرض Swagger أو ملفات OpenAPI تلقائيًا.

## الرؤوس

- `X-REM-Client: 1` لجميع طلبات `/api/`. هو إشارة طلب صريح وليس سرًا أو وسيلة مصادقة.
- `Content-Type: application/json` مع `POST`, `PUT`, `PATCH`. الحد الأقصى 4 MiB للجسم الفعلي.
- عند ضبط الرمز: `Authorization: Bearer …` من عميل موثوق. قراءة الرمز من متغيّر البيئة أفضل من وضعه في سجل الأوامر.
- **✓** في الجدول يعني `X-REM-Confirm: yes` لإجراء مالك مباشر بعد موافقته. لا تستخدم هذا الرأس بدل تحدّي التنفيذ. على عميلك المستقل إظهار التفاصيل والحصول على موافقة الشخص أولًا. لا تستخدم الأداة لتقديم موافقة آلية باسم المستخدم.
- لا يوجد CORS عام. يجب أن يطابق `Origin` إن وُجد مضيف الطلب. لا يدعم خادم النسخة الشخصية جلسات مالكين مستقلين.

## خريطة المسارات

| المسار تحت `/api` | الطريقة | تأكيد المالك | النتيجة |
|---|---|---|---|
| `/state` | GET | — | الهوية والإصدار والتفضيلات والأدوات والوكلاء وتوافر المفتاح ومؤشّرات المحادثات والمهام |
| `/preferences` | PUT | ✓ | كائن تفضيلات، أرسل النسخة الكاملة من `state.preferences` بعد تعديل الحقول |
| `/providers/ollama` | GET | — | استدعاء `/api/tags` للخادم المضبوط |
| `/providers/test` | POST | ✓ | جسم يشبه التفضيلات؛ طلب ثابت لاختبار الاستدلال والزمن |
| `/credentials` | PUT / DELETE | ✓ | `{ "key": "..." }` عند الحفظ؛ يعيد مصدر المفتاح فقط |
| `/conversations` | GET | — | فهرس المحادثات وروابط التشغيل النشط |
| `/conversations/{cid}` | GET | — | الرسائل ومسارات التنفيذ وطلب الإذن إن كان معلقًا |
| `/conversations/{cid}` | PUT / DELETE | ✓ | تغيير العنوان بواسطة `title` أو الحذف بعد انتهاء العمل |
| `/runs` | POST | — | `202`، إنشاء تشغيل وإعادة `id` و`conversation_id` والخطوات |
| `/runs/{rid}` | GET | — | الحالة `status` ورقم الخطوة `cursor` ومعاينة الإذن إن لزم |
| `/runs/{rid}/decision` | POST | تحدٍّ | `challenge` الحالي و`allow` من النوع المنطقي |
| `/runs/{rid}/cancel` | POST | — | جسم `{}` وإيقاف المتبقي، لا تراجع للأعمال المكتملة |
| `/memories?q=...` | GET | — | المعلومات والتفضيلات المطابقة للعبارة الاختيارية |
| `/memories`, `/memories/{id}` | POST، ثم PUT / DELETE | ✓ | `kind: fact أو preference`، و`title` و`content` |
| `/tasks` | GET | — | لوحة المهام وحالاتها |
| `/tasks`, `/tasks/{id}` | POST، ثم PUT / DELETE | ✓ | `title`, `details`, `priority: low/normal/high`, `status: todo/doing/done` |
| `/files`, `/files/content?path=...` | GET | — | فهرس الملفات أو محتوى ملف وبصمته |
| `/files/content` | PUT | ✓ | `path`, `content`, `revision`، للأولية `null` وللتحديث SHA-256 للنسخة الحالية |
| `/files/content?path=...&revision=...` | DELETE | ✓ | حذف نسخة مطابقة |
| `/files/move` | POST | ✓ | `path`, `destination`, `revision` |
| `/files/archive` | GET | ✓ | `application/zip` لملفات مساحة العمل فقط |
| `/audit` | GET | — | أحدث 100 حدث من مخزن يحتفظ بحد أقصى 2000 حدث |
| `/export`, `/import` | GET / POST | ✓ | تنزيل وإعادة دمج أرشيف JSON إصدار 1 |

المعرّفات `id` نصوص عشوائية من 32 خانة ست عشرية. لا يُعاد محتوى المدخلات الوسيطة باستثناء ما تحتاجه معاينة الموافقة. الرسالة النهائية داخل `messages` في المحادثة لا في كائن `Run` المختصر. يربط `run_id` الرسائل بالتشغيل.

## عميل Python صغير مع موافقة بشرية

شغّل الخادم من نافذة أولى، واستعمل هذا المثال من البيئة نفسها في نافذة ثانية. ينفّذ عملية حسابية ثم يطلب حفظ الناتج، مع إتاحة الرفض. لا تطبع معاينات خاصة في سجلات مشتركة.

```python
import os
import time
import httpx

headers = {"X-REM-Client": "1"}
if token := os.getenv("REM_AUTH_TOKEN"):
    headers["Authorization"] = f"Bearer {token}"

with httpx.Client(base_url="http://127.0.0.1:8000/api/", headers=headers,
                  timeout=15, trust_env=False) as http:
    r = http.post("runs", json={"message": "/calc 12 * 8 |> /write example.md"})
    r.raise_for_status()
    job = r.json()
    url = "runs/" + job["id"]
    while job["status"] in {"queued", "running", "waiting"}:
        if job["status"] == "waiting":
            print(job["preview"])
            allow = input("السماح مرة واحدة؟ اكتب نعم للتأكيد: ").strip() == "نعم"
            r = http.post(url + "/decision", json={"challenge": job["challenge"], "allow": allow})
        else:
            time.sleep(1)
            r = http.get(url)
        r.raise_for_status()
        job = r.json()
    print(job["status"], job.get("error"))
    chat = http.get("conversations/" + job["conversation_id"]).raise_for_status().json()
    for message in chat["messages"]:
        if message["role"] == "assistant" and message["run_id"] == job["id"]:
            print(message["content"])
```

لإرسال متابعة، أضف `conversation_id` إلى جسم `/runs`. حقلا `task_id` و`attachment: {path, content}` اختياريان. قيمة `mode` الافتراضية `auto`، وتوجد `chat`, `delegate`, `plan`, `code`, `search`, `calculate`, `summarize`, `analyze_text`, `analyze_code`, `test_code`, `create_task`, `remember`, `write_file`, `report`.

## التعامل مع الأخطاء

يرجع خطأ الطلب مثل `{"error":"invalid_input"}`. أمثلة: `401` للمصادقة، `403` للصلاحية أو أصل مرفوض، `404` لعنصر غير موجود، `409` لتضارب نسخة أو تحدٍّ قديم، `413` للحجم، `415` لنوع الجسم، `422` للمدخل، `429` للمعدل. الخطأ بعد قبول `202` يصل في الكائن بحالة `failed` ورمز `error`، وليس بالضرورة كخطأ نقل HTTP. لا تُعد إرسال قرار أو طلب كتابة تلقائيًا عند انقطاع الاتصال؛ استعلم عن حالة التشغيل والملف أولًا.
