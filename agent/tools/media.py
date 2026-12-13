"""Cloud media & live news tools for the main agent: live RSS news, image generation, and video storyboard."""

from __future__ import annotations

import base64
import urllib.parse
import xml.etree.ElementTree as ET

import httpx

from agent.tools import Outcome, Tool


def register(tools, models, keys):
    async def fetch_news(args, lang):
        query = (args.get("query") or "").strip()
        hl = "ar" if lang in ("ar", "ary") else lang if lang in ("en", "fr", "es") else "ar"
        gl = "MA" if hl == "ar" else "US"
        ceid = f"{gl}:{hl}"
        if query:
            url = f"https://news.google.com/rss/search?q={urllib.parse.quote(query)}&hl={hl}&gl={gl}&ceid={ceid}"
        else:
            url = f"https://news.google.com/rss?hl={hl}&gl={gl}&ceid={ceid}"
        try:
            async with httpx.AsyncClient(timeout=15, follow_redirects=True) as client:
                r = await client.get(url)
                if r.status_code != 200:
                    return Outcome("", "source_unavailable", "network")
            root = ET.fromstring(r.content)
            items = root.findall(".//item")[:8]
            if not items:
                return Outcome("لم يُعثر على أخبار مطابقة حاليًا.", "news")
            lines = [f"### آخر الأخبار{f' · {query}' if query else ''}\n"]
            for idx, it in enumerate(items, 1):
                title = (it.findtext("title") or "").strip()
                pub = (it.findtext("pubDate") or "").strip()
                link = (it.findtext("link") or "").strip()
                lines.append(f"{idx}. **{title}**" + (f" ({pub})" if pub else "") + (f"\n   {link}" if link else ""))
            return Outcome("\n".join(lines), "news")
        except Exception:
            return Outcome("", "source_unavailable", "network")

    async def gen_image(args, lang):
        prompt = (args.get("prompt") or "").strip()
        if not prompt:
            return Outcome("اكتب وصفًا للصورة التي تريد إنشاءها. مثال: `/image غروب شمس فوق جبال الأطلس`", "image")
        openai_key = keys.active_key("openai") if keys is not None else ""
        try:
            async with httpx.AsyncClient(timeout=35, follow_redirects=True) as client:
                if openai_key:
                    r = await client.post(
                        "https://api.openai.com/v1/images/generations",
                        headers={"Authorization": f"Bearer {openai_key}"},
                        json={"model": "gpt-image-1", "prompt": prompt, "size": "1024x1024"},
                    )
                    if r.status_code == 200:
                        data = r.json().get("data", [{}])[0]
                        if data.get("b64_json"):
                            return Outcome(
                                f"تم إنشاء الصورة عبر OpenAI:\n\n![{prompt[:60]}](data:image/png;base64,{data['b64_json']})",
                                "image",
                            )
                        if data.get("url"):
                            return Outcome(f"تم إنشاء الصورة عبر OpenAI:\n\n![{prompt[:60]}]({data['url']})", "image")
                # Keyless fallback via Pollinations Image API
                enc = urllib.parse.quote(prompt[:400])
                url = f"https://image.pollinations.ai/prompt/{enc}?width=768&height=768&nologo=true"
                r = await client.get(url)
                if r.status_code == 200 and r.headers.get("content-type", "").startswith("image/"):
                    ctype = r.headers["content-type"].split(";")[0]
                    b64 = base64.b64encode(r.content).decode("ascii")
                    return Outcome(f"تم إنشاء الصورة:\n\n![{prompt[:60]}](data:{ctype};base64,{b64})", "image")
                return Outcome(
                    f"تعذّر إنشاء الصورة حاليًا (خادم الصور المجاني مزدحم: HTTP {r.status_code}). يمكنك المحاولة بعد قليل أو إضافة مفتاح OpenAI في API Keys Manager.",
                    "image",
                )
        except Exception:
            return Outcome("تعذّر الاتصال بخدمة إنشاء الصور. تحقّق من اتصالك بالإنترنت وأعد المحاولة.", "image")

    async def gen_video(args, lang):
        prompt = (args.get("prompt") or "").strip()
        if not prompt:
            return Outcome("اكتب وصفًا للفيديو الذي تريد إنشاءه. مثال: `/video مشهد سينمائي لمدينة مراكش عند الغروب`", "video")
        storyboard = (
            f"### سيناريو ومخطط الفيديو (Storyboard)\n\n"
            f"**الموضوع:** {prompt}\n\n"
            f"1. **المشهد 1 (0–3ث):** لقطة افتتاحية واسعة تؤسّس المكان والإضاءة.\n"
            f"2. **المشهد 2 (3–7ث):** حركة كاميرا ناعمة تقترب من العنصر الرئيسي مع تفاصيل واضحة.\n"
            f"3. **المشهد 3 (7–10ث):** لقطة ختامية سينمائية بتدرّج لوني دافئ.\n\n"
            f"> *ملاحظة صريحة: توليد ملف فيديو MP4 مباشر عبر السحابة يتطلّب خدمة فيديو مدفوعة (مثل Veo / Runway / Kling) ولا يتوفر مجانًا بلا مفتاح. يمكنك استخدام هذا المخطط والوصف مباشرةً مع أي مولّد فيديو.*"
        )
        return Outcome(storyboard, "video")

    tools.add(
        Tool(
            name="news",
            label="الأخبار المباشرة",
            owner="research",
            description="جلب آخر الأخبار الحية عبر RSS",
            example="/news التكنولوجيا",
            risk="network",
            prepare=lambda step, lang: {"query": step.text.strip()},
            execute=fetch_news,
        )
    )
    tools.add(
        Tool(
            name="generate_image",
            label="إنشاء الصور",
            owner="research",
            description="إنشاء صورة من وصف نصي عبر السحابة",
            example="/image غروب شمس فوق جبال الأطلس",
            risk="network",
            prepare=lambda step, lang: {"prompt": step.text.strip()},
            execute=gen_image,
        )
    )
    tools.add(
        Tool(
            name="generate_video",
            label="إنشاء الفيديوهات",
            owner="research",
            description="إعداد مخطط وسيناريو فيديو من وصف نصي",
            example="/video مشهد سينمائي لمدينة مراكش",
            risk="read",
            prepare=lambda step, lang: {"prompt": step.text.strip()},
            execute=gen_video,
        )
    )
