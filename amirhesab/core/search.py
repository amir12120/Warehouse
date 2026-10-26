"""موتور جست‌وجو و پیشنهاد کالا.

رفتار موردنظر کاربر:
- تایپ «کلگی» → همهٔ کالاهای کلگی‌دار را نشان بده
- تایپ «25 وات» → همهٔ ۲۵ وات‌ها (و 25W ها) از شرکت‌های مختلف
- تایپ «کلگی 25 وات شرکت ایکس» → اگر موجود بود انتخابش کن، اگر نبود
  جنس جدید ساخته شود (این لایه فقط می‌گوید «چیزی پیدا نشد»).

سرعت: همهٔ کالاها در حافظه فیلتر می‌شوند؛ برای مغازه با چند هزار کالا کاملاً سریع است.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Sequence

from .ptext import normalize, search_hay, tokens

MAX_RESULTS = 60


def _field(item: Any, key: str, default=""):
    if isinstance(item, dict):
        return item.get(key, default)
    try:
        return item[key]
    except (TypeError, IndexError, KeyError):
        return getattr(item, key, default)


def score_product(item: Any, norm_query: str, toks: Sequence[str]) -> int:
    """امتیاز یک کالا برای پرس‌وجوی داده‌شده (۰ = هیچ نسبتی ندارد)."""
    name = _field(item, "name", "")
    norm_name = _field(item, "norm", "") or normalize(name)
    hay_name = search_hay(name)
    hay_brand = search_hay(_field(item, "brand", ""))
    hay_cat = search_hay(_field(item, "category", ""))
    hay_all = " ".join(x for x in (hay_name, hay_brand, hay_cat) if x)

    if not toks or not hay_all:
        return 0
    if not all(t in hay_all for t in toks):
        return 0

    score = 0
    if norm_name == norm_query:
        score += 1000                      # تطابق کامل نام
    if len(toks) > 1:
        phrase = " ".join(toks)
        if phrase in hay_name:
            score += 150                   # عبارتِ کامل پشت‌سرهم در نام
        if hay_name.startswith(phrase):
            score += 120
    score += 40 * sum(1 for t in toks if t in hay_name)
    score += 12 * sum(1 for t in toks if t not in hay_name and t in (hay_brand + " " + hay_cat))
    if toks and hay_name.startswith(toks[0]):
        score += 60
    # نامِ کوتاه‌تر = اختصاصی‌تر (وقتی بقیهٔ شرایط برابر است)
    score -= min(len(normalize(name)) // 12, 8)
    return score


def search_products(products: Iterable[Any], query: str, limit: int = MAX_RESULTS) -> List[Dict[str, Any]]:
    """فهرست مرتب‌شدهٔ کالاهای منطبق با پرس‌وجو.

    خروجی: [{'product': item, 'score': int, 'exact': bool}, ...]
    """
    norm_query = normalize(query)
    toks = tokens(query)
    if not toks:
        return []

    found: List[Dict[str, Any]] = []
    for item in products:
        score = score_product(item, norm_query, toks)
        if score <= 0:
            continue
        norm_name = _field(item, "norm", "") or normalize(_field(item, "name", ""))
        found.append({
            "product": item,
            "score": score,
            "exact": norm_name == norm_query,
        })

    found.sort(key=lambda r: (-r["score"], _field(r["product"], "name", "")))
    return found[:limit]


def score_party(item: Any, norm_query: str, toks: Sequence[str]) -> int:
    """امتیاز یک طرف حساب برای پرس‌وجوی نام (۰ = بی‌ربط)."""
    name = _field(item, "name", "")
    norm_name = normalize(name)
    hay_phone = search_hay(_field(item, "phone", ""))
    if not toks:
        return 0
    if not all(t in norm_name or t in hay_phone for t in toks):
        return 0
    score = 0
    if norm_name == norm_query:
        score += 1000
    if norm_query and norm_name.startswith(norm_query):
        score += 200
    if norm_query and norm_query in norm_name:
        score += 100
    if len(toks) > 1 and norm_query in norm_name:
        score += 60
    score += 40 * sum(1 for t in toks if norm_name.startswith(t))
    score += 10 * sum(1 for t in toks if t in norm_name)
    # جست‌وجو با شمارهٔ تلفن هم باید مشتری را پیدا کند
    score += 30 * sum(1 for t in toks if t in hay_phone)
    return score


def search_parties(rows: Iterable[Any], query: str,
                   limit: int = MAX_RESULTS) -> List[Dict[str, Any]]:
    """طرف حساب‌هایی که نامشان با بخشی از نوشتهٔ کاربر می‌خواند.

    خروجی مثل ``search_products`` است: [{'party': row, 'score': int, 'exact': bool}]
    تا انتخاب‌گر مشتری بتواند نام‌های مشابه را زیر هم نشان دهد.
    """
    norm_query = normalize(query)
    toks = tokens(query)
    if not toks:
        return []
    found: List[Dict[str, Any]] = []
    for row in rows:
        score = score_party(row, norm_query, toks)
        if score <= 0:
            continue
        found.append({"party": row, "score": score,
                      "exact": normalize(_field(row, "name", "")) == norm_query})
    found.sort(key=lambda r: (-r["score"], normalize(_field(r["party"], "name", ""))))
    return found[:limit]


def has_exact(products: Iterable[Any], name: str) -> bool:
    """آیا کالایی با همین نام (پس از نرمال‌سازی) از قبل داریم؟"""
    key = normalize(name)
    if not key:
        return False
    for item in products:
        if (_field(item, "norm", "") or normalize(_field(item, "name", ""))) == key:
            return True
    return False


def find_by_norm(products: Iterable[Any], name: str):
    key = normalize(name)
    if not key:
        return None
    for item in products:
        if (_field(item, "norm", "") or normalize(_field(item, "name", ""))) == key:
            return item
    return None
