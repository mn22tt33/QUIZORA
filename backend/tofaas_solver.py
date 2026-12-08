# -*- coding: utf-8 -*-
"""محرّك حل أسئلة امتحان توفاس (TOFAAS — أولى بكالوريا / JavaScript).

يعمل على 4 مستويات متكاملة:
1) تنفيذ ومحاكاة أكواد JavaScript مباشرة في بيئة Node.js معزولة (vm) لحساب المخرجات أو اكتشاف الأخطاء.
2) مطابقة أسئلة وأكواد منهج JavaScript أولى بكالوريا (qureo_answers.json / javascript_grade1.json).
3) قواعد المفاهيم البرمجية الأساسية لـ JavaScript بالعربي والإنجليزي.
4) اختيار احتياطي ذكي بناءً على تطابق الرموز إذا لم تتوفر دلالة مباشرة.
"""
import base64
import io
import json
import os
import re
import subprocess
import threading

_cached_ocr_engine = None
_ocr_lock = threading.Lock()


def _get_ocr_engine():
    global _cached_ocr_engine
    with _ocr_lock:
        if _cached_ocr_engine is not None:
            return _cached_ocr_engine
        try:
            from rapidocr_onnxruntime import RapidOCR
            _cached_ocr_engine = RapidOCR()
        except Exception:
            _cached_ocr_engine = False
        return _cached_ocr_engine


def ocr_base64_image(b64_str):
    """يقرأ النص من صورة Base64 مع ترتيب الأسطر عمودياً وأفقياً."""
    raw = str(b64_str or "").strip()
    if not raw:
        return ""
    if "," in raw and raw.startswith("data:"):
        raw = raw.split(",", 1)[1]
    engine = _get_ocr_engine()
    if not engine:
        return ""
    try:
        import numpy as np
        from PIL import Image, ImageOps
        img_bytes = base64.b64decode(raw)
        img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
        # تكبير الصور الصغيرة وإضافة هامش أبيض لتحسين دقة قراءة النصوص القصيرة ورموز JS
        if img.width < 900:
            scale = 2
            img = img.resize((img.width * scale, img.height * scale))
        img = ImageOps.expand(img, border=40, fill="white")
        result, _ = engine(np.array(img))
        if not result:
            return ""
        items = []
        for box, txt, _conf in result:
            ys = [p[1] for p in box]
            xs = [p[0] for p in box]
            items.append((sum(ys) / len(ys), min(xs), str(txt or "").strip()))
        items.sort(key=lambda it: (round(it[0] / 14.0), it[1]))
        lines = []
        cur_y = None
        cur_parts = []
        for y, _x, txt in items:
            if cur_y is None or abs(y - cur_y) <= 14:
                cur_parts.append(txt)
                if cur_y is None:
                    cur_y = y
            else:
                lines.append(" ".join(cur_parts))
                cur_parts = [txt]
                cur_y = y
        if cur_parts:
            lines.append(" ".join(cur_parts))
        text = "\n".join(lines).strip()
        # تصحيح علامات الترقيم الشائعة في OCR
        text = (
            text.replace("；", ";")
            .replace("“", '"')
            .replace("”", '"')
            .replace("‘", "'")
            .replace("’", "'")
        )
        return text
    except Exception:
        return ""

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
APP_DIR = os.path.dirname(BACKEND_DIR)
JS_GRADE1_PATH = os.path.join(APP_DIR, "data", "answers", "javascript_grade1.json")
QUREO_BANK_PATH = os.path.join(BACKEND_DIR, "data", "qureo_answers.json")

_bank_lock = threading.Lock()
_cached_js_snippets = None

_NODE_SANDBOX_SCRIPT = r"""
const vm = require("vm");
const code = process.env.TOFAAS_CODE || "";
const logs = [];
const sandbox = {
  console: {
    log: (...args) => logs.push(args.map(a => {
      if (a === undefined) return "undefined";
      if (a === null) return "null";
      if (typeof a === "object") {
        try { return JSON.stringify(a); } catch (_) { return String(a); }
      }
      return String(a);
    }).join(" "))
  },
  Math, Number, String, Boolean, Array, Object, JSON, parseInt, parseFloat, isNaN, isFinite, NaN, Infinity, undefined
};
vm.createContext(sandbox);
try {
  vm.runInContext(code, sandbox, { timeout: 900 });
  process.stdout.write(JSON.stringify({ ok: true, logs }));
} catch (err) {
  process.stdout.write(JSON.stringify({ ok: false, error_name: err && err.name || "Error", error_msg: err && err.message || String(err), logs }));
}
"""


def _norm(text):
    if text is None:
        return ""
    s = str(text).strip()
    s = re.sub(r"\s+", " ", s)
    return s


def _strip_quotes(text):
    s = str(text or "").strip()
    if len(s) >= 2 and ((s[0] == '"' and s[-1] == '"') or (s[0] == "'" and s[-1] == "'")):
        return s[1:-1].strip()
    return s


def _load_js_snippets():
    global _cached_js_snippets
    with _bank_lock:
        if _cached_js_snippets is not None:
            return _cached_js_snippets
        snippets = []
        for path in (JS_GRADE1_PATH, QUREO_BANK_PATH):
            if not os.path.isfile(path):
                continue
            try:
                data = json.load(open(path, encoding="utf-8"))
                if not isinstance(data, dict):
                    continue
                for cid, ch in data.items():
                    if not str(cid).startswith("900") or not isinstance(ch, dict):
                        continue
                    for src in (ch, ch.get("talks") if isinstance(ch.get("talks"), dict) else {}, ch.get("tests") if isinstance(ch.get("tests"), dict) else {}):
                        if not isinstance(src, dict):
                            continue
                        for k, v in src.items():
                            txt = ""
                            if isinstance(v, dict):
                                txt = v.get("code") or v.get("value") or ""
                            elif isinstance(v, list) and len(v) >= 2 and v[0] in ("code", "description"):
                                txt = str(v[1] or "")
                            if txt and isinstance(txt, str) and len(txt.strip()) >= 4:
                                snippets.append(txt.strip())
                if snippets:
                    break
            except Exception:
                pass
        _cached_js_snippets = list(dict.fromkeys(snippets))
        return _cached_js_snippets


def _eval_js_sandbox(code):
    """تنفيذ كود JS في بيئة Node.js vm معزولة وإرجاع المخرجات أو الخطأ."""
    code = str(code or "").strip()
    if not code:
        return None
    env = os.environ.copy()
    env["TOFAAS_CODE"] = code
    try:
        proc = subprocess.run(
            ["node", "-e", _NODE_SANDBOX_SCRIPT],
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=2.5,
            creationflags=(subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0),
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return None
        return json.loads(proc.stdout.strip())
    except Exception:
        return None


def _extract_js_from_question(question, explicit_code=""):
    if explicit_code and explicit_code.strip():
        return explicit_code.strip()
    q = str(question or "")
    # محاولة استخراج كود بين ```...``` أو أسطر برمجية تحتوي console.log / let / const / if / for / function
    m = re.search(r"```(?:js|javascript)?\s*([\s\S]+?)```", q, re.IGNORECASE)
    if m:
        return m.group(1).strip()
    code_lines = []
    for line in q.splitlines():
        ls = line.strip()
        if re.search(r"\b(console\.log|let\s+|const\s+|var\s+|if\s*\(|else\b|for\s*\(|while\s*\(|function\s+)", ls) or re.match(r"^[A-Za-z_]\w*\s*(\+\+|--|[+\-*/]?=)", ls) or ls in ("}", "};", "{"):
            code_lines.append(line)
    if code_lines:
        return "\n".join(code_lines).strip()
    return ""


def _match_output_to_choice(logs, choices):
    if not logs or not choices:
        return None
    joined = "\n".join(logs).strip()
    joined_space = " ".join(logs).strip()
    last_line = logs[-1].strip()
    for idx, ch in enumerate(choices):
        c_raw = str(ch or "").strip()
        c_unq = _strip_quotes(c_raw)
        if not c_raw:
            continue
        if c_raw == joined or c_unq == joined or c_raw == joined_space or c_unq == joined_space or c_raw == last_line or c_unq == last_line:
            return idx + 1
        # مطابقة رقمية مثل 5 vs 5.0
        try:
            if float(c_unq) == float(joined):
                return idx + 1
        except Exception:
            pass
    # مطابقة جزئية للسطر الناتج بدون مسافات زائدة
    norm_joined = re.sub(r"\s+", "", joined)
    for idx, ch in enumerate(choices):
        c_norm = re.sub(r"\s+", "", _strip_quotes(ch))
        if c_norm and c_norm == norm_joined:
            return idx + 1
    return None


def _looks_like_js_code(text):
    t = str(text or "").strip()
    return bool(re.search(r"(console\.\w+|print\s*\(|echo\s+|let\s+|const\s+|var\s+|function\s+|if\s*\(|for\s*\(|while\s*\(|=>|\w+\s*=\s*[^=]|\w+\s*\([^)]*\)\s*;?$)", t))


def _solve_by_js_sandbox(question, code, choices):
    js_code = _extract_js_from_question(question, code)
    q_lower = str(question or "").lower()

    # 1) إذا كان السؤال يعرض كوداً ويسأل عن الناتج أو الخطأ
    if js_code:
        res = _eval_js_sandbox(js_code)
        if isinstance(res, dict):
            if res.get("ok"):
                matched = _match_output_to_choice(res.get("logs") or [], choices)
                if matched:
                    return matched, "محاكاة تنفيذ كود JavaScript"
                # لو الناتج فارغ وسأل عن وجود مخرجات أم لا
                if not res.get("logs"):
                    for idx, ch in enumerate(choices):
                        cl = str(ch or "").lower()
                        if any(w in cl for w in ("لا يطبع", "لا شيء", "nothing", "no output", "فارغ")):
                            return idx + 1, "محاكاة تنفيذ كود JavaScript"
            else:
                # الكود يحتوي خطأ برمجي (SyntaxError / ReferenceError)
                err_name = str(res.get("error_name") or "").lower()
                for idx, ch in enumerate(choices):
                    cl = str(ch or "").lower()
                    if any(w in cl for w in ("خطأ", "error", "syntaxerror", "referenceerror", err_name)):
                        return idx + 1, "اكتشاف خطأ برمجي في الكود"

    # 2) الوضع العكسي: الاختيارات نفسها عبارة عن أكواد JS
    if choices and sum(1 for c in choices if _looks_like_js_code(c)) >= 2:
        # استخراج النص المطلوب طباعته من السؤال إن وجد
        target_lits = re.findall(r'["\']([^"\']{1,80})["\']', str(question or ""))
        asks_error = any(w in q_lower for w in ("خطأ", "خاطئ", "غلط", "error", "incorrect", "invalid"))
        asks_valid = any(w in q_lower for w in ("صحيح", "يعمل", "بدون خطأ", "يطبع", "output", "print", "يعرض", "عرض"))

        evals = []
        for idx, ch in enumerate(choices):
            ev = _eval_js_sandbox(ch)
            evals.append((idx + 1, ch, ev))

        # أ) مطابقة المخرجات متعددة الأسطر (نمط TOFAAS: "حدد البرنامج الذي يقوم بإخراج ما يلي:")
        q_lines_clean = [
            ln.strip()
            for ln in str(question or "").replace("\r\n", "\n").split("\n")
            if ln.strip()
        ]
        # استبعاد سطر رأس السؤال مثل "حدد البرنامج الذي يقوم بإخراج ما يلي:"
        header_re = re.compile(r"(حدد|اختر|البرنامج|الكود|إخراج|اخراج|يطبع|الناتج|output|following|program)", re.IGNORECASE)
        expected_lines = [ln for i, ln in enumerate(q_lines_clean) if not (i == 0 and header_re.search(ln))]
        if expected_lines:
            expected_norm = "\n".join(re.sub(r"\s+", " ", ln).strip() for ln in expected_lines)
            best_idx = None
            best_score = -1
            for idx1, ch, ev in evals:
                if not ev or not ev.get("ok") or not ev.get("logs"):
                    continue
                actual_lines = [re.sub(r"\s+", " ", str(x)).strip() for x in ev["logs"] if str(x).strip()]
                actual_norm = "\n".join(actual_lines)
                if actual_norm == expected_norm:
                    return idx1, "تجربة الأكواد ومطابقة المخرجات بالكامل"
                # حساب عدد الأسطر المتطابقة بالترتيب
                score = 0
                for el in expected_lines:
                    el_n = re.sub(r"\s+", " ", el).strip()
                    if el_n in actual_lines:
                        score += 2
                if actual_lines == expected_lines:
                    score += 10
                if len(actual_lines) == len(expected_lines):
                    score += 1
                if score > best_score:
                    best_score = score
                    best_idx = idx1
            if best_idx and best_score >= 2:
                return best_idx, "تجربة الأكواد ومطابقة المخرجات"

        if target_lits:
            for idx1, ch, ev in evals:
                if ev and ev.get("ok") and ev.get("logs"):
                    out = "\n".join(ev["logs"])
                    if any(lit == out or lit in out for lit in target_lits):
                        return idx1, "تجربة وتشغيل أكواد الاختيارات"

        if asks_error:
            err_hits = [idx1 for idx1, _, ev in evals if ev and not ev.get("ok")]
            if len(err_hits) == 1:
                return err_hits[0], "كشف الكود الذي يسبب خطأ عند التشغيل"

        if asks_valid:
            ok_hits = [idx1 for idx1, _, ev in evals if ev and ev.get("ok")]
            if len(ok_hits) == 1:
                return ok_hits[0], "التحقق من صحة صياغة الكود وتشغيله"

    return None, None


_CONCEPT_RULES = [
    (
        ("طباعة", "اطبع", "يطبع", "تطبع", "وحدة التحكم", "الشاشة", "console", "output", "display"),
        ("console.log",),
        "قواعد أساسيات JavaScript",
    ),
    (
        ("متغير", "تعريف متغير", "إنشاء متغير", "declare a variable", "variable"),
        ("let ", "const ", "var "),
        "قواعد تعريف المتغيرات",
    ),
    (
        ("ثابت", "لا يتغير", "constant"),
        ("const ",),
        "قواعد الثوابت في JavaScript",
    ),
    (
        ("تعليق", "تعطيل", "comment", "ملاحظة"),
        ("//", "/*"),
        "قواعد التعليقات",
    ),
    (
        ("مساواة صارمة", "المقارنة الصارمة", "للمقارنة الصارمة", "قيمة ونوع", "القيمة والنوع", "النوع والقيمة", "تساوي تماماً", "strict equality"),
        ("===",),
        "قواعد معاملات المقارنة",
    ),
    (
        ("لا يساوي", "عدم التساوي", "not equal"),
        ("!==", "!="),
        "قواعد معاملات المقارنة",
    ),
    (
        ("كلا الشرطين", "الشرطين معاً", "و المنطقي", "logical and", "both conditions"),
        ("&&",),
        "المعاملات المنطقية",
    ),
    (
        ("أحد الشرطين", "على الأقل", "أو المنطقي", "logical or", "either"),
        ("||",),
        "المعاملات المنطقية",
    ),
    (
        ("عدد العناصر", "طول المصفوفة", "length of array", "number of elements"),
        (".length",),
        "قواعد المصفوفات",
    ),
    (
        ("أول عنصر", "فهرس أول", "first element", "index of the first"),
        ("[0]", "0"),
        "قواعد فهرسة المصفوفات",
    ),
    (
        ("باقي القسمة", "modulo", "remainder"),
        ("%",),
        "المعاملات الحسابية",
    ),
    (
        ("إرجاع قيمة", "ترجع قيمة", "return a value", "مخرجات الدالة"),
        ("return",),
        "قواعد الدوال",
    ),
    (
        ("تكرار", "حلقة", "loop", "repeat"),
        ("for", "while"),
        "قواعد الحلقات التكرارية",
    ),
    (
        ("الشرط", "جملة شرطية", "conditional", "إذا"),
        ("if",),
        "قواعد الجمل الشرطية",
    ),
]


def _solve_by_concepts(question, choices):
    q_lower = str(question or "").lower()
    if not choices:
        return None, None
    for q_kws, c_kws, reason in _CONCEPT_RULES:
        if any(kw in q_lower for kw in q_kws):
            hits = []
            for idx, ch in enumerate(choices):
                cl = str(ch or "").lower()
                if any(ck in cl for ck in c_kws):
                    hits.append(idx + 1)
            if len(hits) == 1:
                return hits[0], reason
    return None, None


def _solve_by_bank_match(question, code, choices):
    snippets = _load_js_snippets()
    if not snippets or not choices:
        return None, None
    q_lits = set(re.findall(r'["\']([A-Za-z0-9 _!?\.,+-]{3,})["\']', f"{question}\n{code}"))
    if not q_lits:
        return None, None
    best_idx = None
    best_score = 0
    for idx, ch in enumerate(choices):
        cl = str(ch or "")
        score = 0
        for snip in snippets:
            if any(lit in snip for lit in q_lits) and (cl.strip() in snip or _strip_quotes(cl) in snip):
                score += 1
        if score > best_score:
            best_score = score
            best_idx = idx + 1
    if best_idx and best_score > 0:
        return best_idx, "مطابقة بنك منهج JavaScript"
    return None, None


def parse_raw_question_and_choices(raw_text):
    """يفصل النص المنسوخ من شاشة الامتحان إلى (question, code, choices)."""
    text = str(raw_text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        return "", "", []

    raw_lines = [ln.strip() for ln in text.split("\n")]
    lines = [ln for ln in raw_lines if ln]
    if not lines:
        return "", "", []

    # 1) محاولة استخراج اختيارات مرقمة: 1. / 1) / 1- / A. / B) / أ) / - / *
    choice_re = re.compile(
        r"^(?:[\(\[]?([1-6]|[A-Da-d]|[أبجدهـ])[\)\].:\-–]\s+|[-•●▪]\s+)(.+)$"
    )
    numbered_choices = []
    before_choices = []
    found_first_choice = False
    for ln in lines:
        m = choice_re.match(ln)
        if m and len(numbered_choices) < 6:
            found_first_choice = True
            numbered_choices.append(m.group(2).strip())
        elif not found_first_choice:
            before_choices.append(ln)

    choices = []
    q_lines = []
    if len(numbered_choices) >= 2:
        choices = numbered_choices
        q_lines = before_choices
    else:
        # 2) استبعاد أزرار التنقل الشائعة في نهاية الصفحة وأخذ آخر 4 أسطر كاختيارات
        nav_noise = {
            "التالي", "السابق", "إرسال", "ارسال", "إنهاء", "انهاء", "حفظ",
            "next", "previous", "prev", "submit", "finish", "save", "skip",
        }
        filtered = [ln for ln in lines if ln.lower() not in nav_noise]
        if len(filtered) >= 5:
            choices = filtered[-4:]
            q_lines = filtered[:-4]
        elif len(filtered) >= 3:
            choices = filtered[-2:]
            q_lines = filtered[:-2]
        else:
            q_lines = filtered

    # فصل الكود عن نص السؤال إن وجد
    code_lines = []
    text_lines = []
    js_line_re = re.compile(
        r"(console\.log|let\s+|const\s+|var\s+|function\s+|for\s*\(|while\s*\(|if\s*\(|return\b|[;{}])"
    )
    for ln in q_lines:
        if js_line_re.search(ln):
            code_lines.append(ln)
        else:
            text_lines.append(ln)

    question = "\n".join(text_lines).strip() or "\n".join(q_lines).strip()
    code = "\n".join(code_lines).strip()
    return question, code, choices


def solve_tofaas_question(question="", code="", choices=None, raw_text="", question_image="", choice_images=None):
    """يحل سؤال توفاس اختياري ويعيد رقم الاختيار (1-based) والنص وطريقة الحل."""
    if question_image and not str(code or "").strip():
        q_ocr = ocr_base64_image(question_image)
        if q_ocr:
            question = f"{question}\n{q_ocr}".strip() if str(question or "").strip() else q_ocr

    clean_choices = [str(c).strip() for c in (choices or []) if str(c or "").strip()]
    if not clean_choices and choice_images:
        ocr_choices = []
        for img_b64 in choice_images:
            txt = ocr_base64_image(img_b64)
            ocr_choices.append(txt or "(صورة)")
        if any(c != "(صورة)" for c in ocr_choices):
            clean_choices = ocr_choices

    if raw_text and (not clean_choices or not str(question or "").strip()):
        pq, pc, pch = parse_raw_question_and_choices(raw_text)
        if not str(question or "").strip():
            question = pq
        if not str(code or "").strip():
            code = pc
        if not clean_choices:
            clean_choices = pch

    if not clean_choices:
        return {
            "ok": False,
            "error": "لم يتم العثور على اختيارات للسؤال في الصفحة.",
        }

    # 1) محاكاة وتنفيذ JavaScript
    idx, method = _solve_by_js_sandbox(question, code, clean_choices)
    confidence = "عالية"

    # 2) مطابقة منهج أولى بكالوريا JavaScript
    if idx is None:
        idx, method = _solve_by_bank_match(question, code, clean_choices)
        confidence = "عالية"

    # 3) القواعد والمفاهيم البرمجية
    if idx is None:
        idx, method = _solve_by_concepts(question, clean_choices)
        confidence = "متوسطة"

    # 4) مطابقة دلالية احتياطية
    if idx is None:
        q_tokens = set(re.findall(r"[A-Za-z0-9_\u0621-\u064A]{2,}", f"{question} {code}".lower()))
        best_i, best_s = 1, -1
        for i, ch in enumerate(clean_choices, start=1):
            c_tokens = set(re.findall(r"[A-Za-z0-9_\u0621-\u064A]{2,}", ch.lower()))
            sc = len(q_tokens & c_tokens)
            if sc > best_s:
                best_s = sc
                best_i = i
        idx = best_i
        method = "تحليل ومقارنة نص الاختيارات"
        confidence = "استرشادية" if best_s <= 0 else "متوسطة"

    idx = max(1, min(int(idx), len(clean_choices)))
    return {
        "ok": True,
        "choice_number": idx,
        "answer_text": clean_choices[idx - 1],
        "method": method,
        "confidence": confidence,
        "total_choices": len(clean_choices),
    }
