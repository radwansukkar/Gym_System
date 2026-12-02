"""owner_stats.py - حسبة الدفع لتطبيق المالك فقط (مش جزء من برنامج الجيم)

بتقرأ من نسخة البيانات اللي نزّلها OwnerViewer (db.db() فيها للقراءة فقط).

التعريفات:
- المحصّل = الدفعات اللي انقبضت بالفترة حسب تاريخ الدفع (بتشمل تسديد ديون اشتراكات قديمة).
- المبيعات = مجموع أسعار الاشتراكات اللي انعملت بالفترة (جديدة + تجديدات) حسب تاريخ إنشائها،
  حتى لو ما انقبض كل ثمنها.
- المتبقي حالياً = كل ما على اللاعبين من ديون لهلأ (مش مرتبط بالفترة).
"""
from datetime import date, timedelta

import db

MONTHS_AR = ["كانون الثاني", "شباط", "آذار", "نيسان", "أيار", "حزيران", "تموز", "آب", "أيلول",
             "تشرين الأول", "تشرين الثاني", "كانون الأول"]


def month_label(key):
    """"2026-11" -> "تشرين الثاني 2026"."""
    year, month = key.split("-")
    return f"{MONTHS_AR[int(month) - 1]} {year}"


def months_between(start, end):
    """كل الشهور (YYYY-MM) من شهر start لشهر end."""
    out, y, m = [], start.year, start.month
    while (y, m) <= (end.year, end.month):
        out.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def quick_range(name, today=None):
    """فترات جاهزة: this_month / last_month / last_30 / this_year -> (من، إلى)."""
    today = today or date.today()
    if name == "this_month":
        return today.replace(day=1), today
    if name == "last_month":
        last_prev = today.replace(day=1) - timedelta(days=1)
        return last_prev.replace(day=1), last_prev
    if name == "last_30":
        return today - timedelta(days=29), today
    if name == "this_year":
        return today.replace(month=1, day=1), today
    raise ValueError("فترة غير معروفة")


def payments_report(start, end, gender=None):
    """
    تقرير الدفع من start لـ end (شاملين الطرفين). gender: قسم واحد أو None للكل.
    بيرجع dict: collected, payments_count, sales, new_subs, renewals, days, avg_per_day,
    months [...], types [...], sections [...], outstanding.
    """
    if end < start:
        raise ValueError("تاريخ النهاية قبل تاريخ البداية")
    s, e = start.isoformat(), end.isoformat()
    pay_from = ("FROM payments p JOIN subscriptions s ON s.id=p.subscription_id "
                "JOIN members m ON m.id=s.member_id WHERE date(p.paid_at) BETWEEN ? AND ? "
                "AND (? IS NULL OR m.gender=?)")
    sub_from = ("FROM subscriptions s JOIN members m ON m.id=s.member_id "
                "WHERE date(s.created_at) BETWEEN ? AND ? AND (? IS NULL OR m.gender=?)")
    args = (s, e, gender, gender)

    with db.db() as c:
        collected, payments_count = c.execute(
            "SELECT COALESCE(SUM(p.amount),0), COUNT(*) " + pay_from, args).fetchone()
        sales, new_subs, renewals = c.execute(
            "SELECT COALESCE(SUM(s.price),0), COALESCE(SUM(s.is_renewal=0),0), "
            "COALESCE(SUM(s.is_renewal),0) " + sub_from, args).fetchone()

        pay_month = {r["k"]: r["total"] for r in c.execute(
            "SELECT strftime('%Y-%m', p.paid_at) AS k, SUM(p.amount) AS total " + pay_from + " GROUP BY k", args)}
        sub_month = {r["k"]: r for r in c.execute(
            "SELECT strftime('%Y-%m', s.created_at) AS k, SUM(s.is_renewal=0) AS new_n, "
            "SUM(s.is_renewal) AS renew_n, SUM(s.price) AS sales " + sub_from + " GROUP BY k", args)}
        months = []
        for key in months_between(start, end):
            r = sub_month.get(key)
            months.append({"month": key, "label": month_label(key), "collected": pay_month.get(key, 0) or 0,
                           "new_subs": r["new_n"] if r else 0, "renewals": r["renew_n"] if r else 0,
                           "sales": r["sales"] if r else 0})

        pay_type = {r["k"]: r["total"] for r in c.execute(
            "SELECT s.sub_type AS k, SUM(p.amount) AS total " + pay_from + " GROUP BY k", args)}
        sub_type = {r["k"]: r for r in c.execute(
            "SELECT s.sub_type AS k, COUNT(*) AS n, SUM(s.price) AS sales " + sub_from + " GROUP BY k", args)}
        order = {n: i for i, n in enumerate(db.list_sub_types(active_only=False))}
        types = []
        for name in sorted(set(pay_type) | set(sub_type), key=lambda n: (order.get(n, 9999), n)):
            r = sub_type.get(name)
            types.append({"name": name, "collected": pay_type.get(name, 0) or 0,
                          "subs": r["n"] if r else 0, "sales": r["sales"] if r else 0})

        sections = []
        for r in c.execute("SELECT m.gender AS g, SUM(p.amount) AS total " + pay_from + " GROUP BY g", args):
            sections.append({"gender": r["g"], "name": db.SECTION_NAMES.get(r["g"], "غير محدد"),
                             "collected": r["total"]})
        sections.sort(key=lambda x: {"ذكر": 0, "أنثى": 1}.get(x["gender"], 2))

        price_all = c.execute(
            "SELECT COALESCE(SUM(s.price),0) FROM subscriptions s JOIN members m ON m.id=s.member_id "
            "WHERE (? IS NULL OR m.gender=?)", (gender, gender)).fetchone()[0]
        paid_all = c.execute(
            "SELECT COALESCE(SUM(p.amount),0) FROM payments p JOIN subscriptions s ON s.id=p.subscription_id "
            "JOIN members m ON m.id=s.member_id WHERE (? IS NULL OR m.gender=?)", (gender, gender)).fetchone()[0]

    days = (end - start).days + 1
    return {"start": s, "end": e, "days": days, "collected": collected, "payments_count": payments_count,
            "sales": sales, "new_subs": new_subs, "renewals": renewals,
            "avg_per_day": collected / days, "months": months, "types": types, "sections": sections,
            "outstanding": price_all - paid_all}
