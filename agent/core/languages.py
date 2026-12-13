"""Language choice for tool results and the language directive sent to language models."""

import re

LANGUAGES = {
    "ar": "Modern Standard Arabic (العربية الفصحى)",
    "ary": "Moroccan Darija in Arabic script (الدارجة المغربية)",
    "en": "English",
    "fr": "French",
    "es": "Spanish",
}


def detect(text: str, preference: str = "auto", fallback: str = "ar") -> str:
    if preference != "auto":
        return preference
    sample = text.lower().split("```", 1)[0][:1000]
    if re.search("[\u0621-\u064a]", sample):
        if re.search(
            r"\b(?:واش|بغيت|بغينا|دابا|دبا|بزاف|عافاك|ديالي|ديال|كيفاش|شنو|هاد|شحال|علاش|كتقدر|عاونّي|عاوني|حسبلي|صايب|قلب|ليّا|كيداير|سلامات|شكون|ليا|كتدير)\b",
            sample,
        ):
            return "ary"
        return "ar"
    if re.search(r"\b(?:bghit|wach|3afak|3lach|chno|kifach|ch7al|salam|daba)\b", sample):
        return "ary"
    if re.search(
        r"[¿¡ñáíóú]|\b(?:hola|gracias|escribe|recuerda|resume el|calcula|calcular|busca|buscar|analiza|archivo|crea|tarea|dame|quiero|para|código|puedes|qué|cómo|una|español|texto|del|sobre|cuanto|informe|explica|ayúdame|lista|mi|el|por favor)\b",
        sample,
    ):
        return "es"
    if re.search(
        r"[àâçèêëîïôùûœé]|\b(?:bonjour|merci|salut|qui es-tu|que peux-tu faire|calcule|calculer|cherche|recherche|analyse|résume|fichier|crée|une|tâche|mon|je|peux|quel|quelle|comment|aide|pour|le|la|les|avec|texte|rapport|dans|sur|explique|est|français)\b",
        sample,
    ):
        return "fr"
    if re.search("[a-z]", sample):
        return "en"
    return fallback


def tr(lang, ar, ary, en, fr, es):
    return {"ar": ar, "ary": ary, "en": en, "fr": fr, "es": es}.get(lang, ar)


def label(lang, key):
    return tr(lang, *LABELS[key])


LABELS = {
    "result": ("النتيجة", "النتيجة", "Result", "Résultat", "Resultado"),
    "words": ("الكلمات", "الكلمات", "Words", "Mots", "Palabras"),
    "chars": ("الأحرف", "الحروف", "Characters", "Caractères", "Caracteres"),
    "lines": ("الأسطر", "السطور", "Lines", "Lignes", "Líneas"),
    "sentences": ("الجمل", "الجمل", "Sentences", "Phrases", "Frases"),
    "keywords": (
        "أكثر الكلمات تكرارًا",
        "كلمات تكررو بزاف",
        "Top words",
        "Mots fréquents",
        "Palabras frecuentes",
    ),
    "extract": (
        "ملخص استخراجي",
        "الخلاصة من النص",
        "Extractive summary",
        "Résumé extractif",
        "Resumen extractivo",
    ),
    "sources": (
        "مصادر من ويكيبيديا",
        "مصادر من ويكيبيديا",
        "Wikipedia sources",
        "Sources Wikipédia",
        "Fuentes de Wikipedia",
    ),
    "none": (
        "لا توجد نتائج.",
        "ما لقيت حتى نتيجة.",
        "No results.",
        "Aucun résultat.",
        "Sin resultados.",
    ),
    "saved": ("حُفظ الملف", "خزّنت الملف", "Saved file", "Fichier enregistré", "Archivo guardado"),
    "moved": ("نُقل الملف إلى", "حوّلت الملف لـ", "Moved to", "Déplacé vers", "Movido a"),
    "new_project": (
        "أُنشئ المشروع",
        "صايبت المشروع",
        "Project created",
        "Projet créé",
        "Proyecto creado",
    ),
    "files": ("الملفات", "الملفات", "Files", "Fichiers", "Archivos"),
    "task": ("أُضيفت المهمة", "زدت المهمة", "Task added", "Tâche ajoutée", "Tarea añadida"),
    "memory": (
        "حُفظت المعلومة",
        "حفظت هاد المعلومة",
        "Memory saved",
        "Information mémorisée",
        "Información guardada",
    ),
    "report": ("تقرير", "تقرير", "Report", "Rapport", "Informe"),
    "syntax": (
        "البنية النحوية صحيحة",
        "ما لقيتش خطأ فالصياغة",
        "Syntax is valid",
        "Syntaxe valide",
        "Sintaxis válida",
    ),
    "syntax_err": (
        "خطأ نحوي في السطر",
        "كاين خطأ فالسطر",
        "Syntax error on line",
        "Erreur de syntaxe à la ligne",
        "Error de sintaxis en la línea",
    ),
    "functions": ("الدوال", "الدوال", "Functions", "Fonctions", "Funciones"),
    "classes": ("الأصناف", "الأصناف", "Classes", "Classes", "Clases"),
    "imports": ("الوحدات المستوردة", "المكتبات", "Imports", "Imports", "Importaciones"),
    "review": (
        "استدعاءات تستحق المراجعة",
        "استدعاءات خاصها مراجعة",
        "Calls to review",
        "Appels à vérifier",
        "Llamadas que revisar",
    ),
    "passed": (
        "اكتمل التنفيذ المعزول بنجاح",
        "التنفيذ المعزول داز بنجاح",
        "Isolated run succeeded",
        "Exécution isolée réussie",
        "Ejecución aislada correcta",
    ),
    "exit": ("رمز الخروج", "كود الخروج", "Exit code", "Code de sortie", "Código de salida"),
    "partial": (
        "نتائج الخطوات المكتملة",
        "نتائج الخطوات اللي سالاو",
        "Completed steps",
        "Étapes terminées",
        "Pasos completados",
    ),
    "plan": ("خطة التنفيذ", "خطة الخدمة", "Execution plan", "Plan d’exécution", "Plan de ejecución"),
    "answers": ("ردّ", "الجواب", "Answer", "Réponse", "Respuesta"),
}
