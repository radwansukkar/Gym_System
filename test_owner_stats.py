"""test_owner_stats.py - اختبار حسبة الدفع (owner_stats.py) على قاعدة مؤقتة بأرقام محسوبة يدوياً"""
import os
from datetime import date, timedelta

import db
import owner_stats as st

db.DB_PATH = "test_owner_stats.db"
if os.path.exists(db.DB_PATH):
    os.remove(db.DB_PATH)
db.init_db()

today = date.today()
this_first = today.replace(day=1)
last_end = this_first - timedelta(days=1)            # آخر يوم بالشهر الماضي
last_first = last_end.replace(day=1)
two_end = last_first - timedelta(days=1)             # آخر يوم قبل شهرين
two_first = two_end.replace(day=1)
stamp = lambda d: d.isoformat() + " 10:00:00"


def move(member_id, day):
    """بنرجّع اشتراكات ودفعات لاعب لتاريخ معين."""
    with db.db() as c:
        c.execute("UPDATE subscriptions SET created_at=? WHERE member_id=?", (stamp(day), member_id))
        c.execute("UPDATE payments SET paid_at=? WHERE subscription_id IN "
                  "(SELECT id FROM subscriptions WHERE member_id=?)", (stamp(day), member_id))


def expect_error(fn):
    try:
        fn()
    except ValueError:
        return
    raise SystemExit("لازم يرفض")


# بيانات: (هالشهر) m1 حديد 100/100، m2 ايروبيك 60 دفع 30 ثم سدد 20، تجديد m3 حديد 50/50
m1 = db.add_member("م1", "1", "حديد", 30, 100, 100, gender="ذكر")["member_id"]
m2 = db.add_member("م2", "2", "ايروبيك", 30, 60, 30, gender="أنثى")["member_id"]
# (الشهر الماضي) m3 حديد 80/80 بتاريخ 15
m3 = db.add_member("م3", "3", "حديد", 30, 80, 80, gender="ذكر")["member_id"]
move(m3, last_first.replace(day=15))
db.renew_subscription(m3, 30, 50, 50, sub_type="حديد")           # تجديد اليوم (هالشهر)
db.pay_remaining(m2, 20)                                          # تسديد اليوم
# (قبل شهرين) m4 بوكسينج 40 بدون دفع
m4 = db.add_member("م4", "4", "بوكسينج", 30, 40, 0, gender="ذكر")["member_id"]
move(m4, two_first.replace(day=10))

# 1) هالشهر، كل الأقسام
r = st.payments_report(this_first, today)
assert r["collected"] == 200 and r["payments_count"] == 4, r
assert r["sales"] == 210 and r["new_subs"] == 2 and r["renewals"] == 1, r
assert r["outstanding"] == 50, r["outstanding"]                    # م2: 10 + م4: 40
assert len(r["months"]) == 1 and r["months"][0]["collected"] == 200
assert {t["name"]: (t["collected"], t["subs"], t["sales"]) for t in r["types"]} == \
    {"حديد": (150, 2, 150), "ايروبيك": (50, 1, 60)}
assert [(s["name"], s["collected"]) for s in r["sections"]] == [("شباب", 150), ("نساء", 50)]
assert r["days"] == (today - this_first).days + 1
assert abs(r["avg_per_day"] - 200 / r["days"]) < 1e-9
print("1) this month ok")

# 2) الشهر الماضي (من quick_range)
a, b = st.quick_range("last_month")
assert (a, b) == (last_first, last_end)
r = st.payments_report(a, b)
assert r["collected"] == 80 and r["sales"] == 80 and r["new_subs"] == 1 and r["renewals"] == 0
assert [(t["name"], t["collected"]) for t in r["types"]] == [("حديد", 80)]
print("2) last month ok")

# 3) فترة 3 شهور: كل شهر لحاله + الشهور الفاضية بتظهر بأصفار
r = st.payments_report(two_first, today)
assert [m["month"] for m in r["months"]] == [two_first.strftime("%Y-%m"), last_first.strftime("%Y-%m"),
                                             this_first.strftime("%Y-%m")]
assert [m["collected"] for m in r["months"]] == [0, 80, 200]
assert [m["sales"] for m in r["months"]] == [40, 80, 210]
assert [m["new_subs"] for m in r["months"]] == [1, 1, 2] and [m["renewals"] for m in r["months"]] == [0, 0, 1]
assert r["collected"] == 280 and r["sales"] == 330 and r["new_subs"] == 4 and r["renewals"] == 1
assert sum(m["collected"] for m in r["months"]) == r["collected"] and sum(m["sales"] for m in r["months"]) == r["sales"]
r = st.payments_report(last_first, last_first.replace(day=14))          # فترة قبل الدفعة بيوم
assert r["collected"] == 0 and r["payments_count"] == 0 and r["sales"] == 0
r = st.payments_report(last_first.replace(day=15), last_first.replace(day=15))   # يوم واحد (الطرفين شاملين)
assert r["collected"] == 80 and r["days"] == 1
print("3) multi-month ok")

# 4) فلترة القسم
rm = st.payments_report(this_first, today, "ذكر"); rf = st.payments_report(this_first, today, "أنثى")
assert rm["collected"] == 150 and rm["sales"] == 150 and rm["new_subs"] == 1 and rm["renewals"] == 1
assert rf["collected"] == 50 and rf["sales"] == 60 and rf["new_subs"] == 1 and rf["renewals"] == 0
assert rm["collected"] + rf["collected"] == st.payments_report(this_first, today)["collected"]
assert rm["outstanding"] == 40 and rf["outstanding"] == 10
assert [s["name"] for s in rm["sections"]] == ["شباب"] and [s["name"] for s in rf["sections"]] == ["نساء"]
print("4) section filter ok")

# 5) فترات جاهزة وأخطاء
assert st.quick_range("this_month", date(2026, 11, 8)) == (date(2026, 11, 1), date(2026, 11, 8))
assert st.quick_range("last_month", date(2026, 1, 5)) == (date(2025, 12, 1), date(2025, 12, 31))
assert st.quick_range("last_30", date(2026, 11, 30)) == (date(2026, 11, 1), date(2026, 11, 30))
assert st.quick_range("this_year", date(2026, 11, 8)) == (date(2026, 1, 1), date(2026, 11, 8))
expect_error(lambda: st.quick_range("غلط"))
expect_error(lambda: st.payments_report(today, today - timedelta(days=1)))
assert st.months_between(date(2025, 11, 20), date(2026, 2, 1)) == ["2025-11", "2025-12", "2026-01", "2026-02"]
assert st.month_label("2026-11") == "تشرين الثاني 2026" and st.month_label("2026-01") == "كانون الثاني 2026"
print("5) quick ranges / errors ok")

# 6) قاعدة فاضية
os.remove(db.DB_PATH)
db.init_db()
r = st.payments_report(this_first, today)
assert r["collected"] == 0 and r["sales"] == 0 and r["outstanding"] == 0 and r["types"] == [] and r["sections"] == []
os.remove(db.DB_PATH)
print("6) empty db ok")
print("\nكل اختبارات حسبة الدفع نجحت ✅")
