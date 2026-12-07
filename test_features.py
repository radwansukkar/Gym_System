"""test_features.py - اختبار الميزات الجديدة: أنواع اشتراك ديناميكية، ملاحظات، سجل الحضور، إحصائيات الأنواع"""
import os
import sqlite3
from datetime import datetime, time as dtime, timedelta

import db

db.DB_PATH = "test_features.db"
if os.path.exists(db.DB_PATH):
    os.remove(db.DB_PATH)
db.init_db()


def at(h, m, s=0, day=None):
    return datetime.combine(day or db._today(), dtime(h, m, s))


def expect_error(fn, text=None):
    try:
        fn()
    except ValueError as e:
        if text:
            assert text in str(e), str(e)
        return
    raise SystemExit("لازم يرفض")


# 1) الأنواع الأولية
assert db.list_sub_types() == ["حديد", "ايروبيك", "بوكسينج"]
db.init_db()                                                     # تشغيل ثاني ما بيكرر الزرع
assert db.list_sub_types() == ["حديد", "ايروبيك", "بوكسينج"]
print("1) default types ok")

# 2) إضافة نوع جديد وتعديل اسمه وإيقافه
assert db.add_sub_type("  يوغا   مبتدئين ") == "يوغا مبتدئين"
assert db.list_sub_types()[-1] == "يوغا مبتدئين"
for bad, text in (("", "اكتب"), ("   ", "اكتب"), ("حديد", "موجود"), ("حديد ", "موجود"), ("أ+ب", "+"), ("س" * 31, "طويل")):
    expect_error(lambda b=bad: db.add_sub_type(b), text)
yoga = db.add_member("لاعبة يوغا", "1", "يوغا مبتدئين", 30, 40, 40, gender="أنثى")["member_id"]
assert db.get_member(yoga)["sub_type"] == "يوغا مبتدئين"
assert db.rename_sub_type("يوغا مبتدئين", "يوغا") == "يوغا"
assert db.get_member(yoga)["sub_type"] == "يوغا" and "يوغا" in db.list_sub_types()
assert db.member_history(yoga)[0]["sub_type"] == "يوغا"          # الاسم اتغير بالسجل كمان
expect_error(lambda: db.rename_sub_type("يوغا", "حديد"), "بنفس الاسم")
expect_error(lambda: db.rename_sub_type("ما في", "x"), "غير موجود")
db.rename_sub_type("يوغا", "يوغا")                                # نفس الاسم: ما بيعمل شي
print("2) add / rename ok")

# 3) نوع موقوف: ما بيقبل لاعب جديد، بس بيقبل تجديد اللي عنده
db.set_sub_type_active("يوغا", False)
assert "يوغا" not in db.list_sub_types() and "يوغا" in db.list_sub_types(active_only=False)
expect_error(lambda: db.add_member("جديد", "2", "يوغا", 30, 10, 10, gender="أنثى"), "موقوف")
res = db.renew_subscription(yoga, 30, 40, 40, sub_type="يوغا")
assert res["is_renewal"] is True                                  # اللاعبة عندها النوع: بتقدر تجدد
expect_error(lambda: db.renew_subscription(yoga, 30, 1, 1, sub_type="غير موجود"), "غير صحيح")
db.set_sub_type_active("يوغا", True)
for name in ("بوكسينج", "ايروبيك", "يوغا"):
    db.set_sub_type_active(name, False)
expect_error(lambda: db.set_sub_type_active("حديد", False), "واحد مفعّل")   # آخر نوع مفعّل
for name in ("بوكسينج", "ايروبيك", "يوغا"):
    db.set_sub_type_active(name, True)
print("3) active / inactive ok")

# 4) ملاحظة اللاعب: تسجيل، ظهور عند البصمة، تعديل بالتجديد وبالتعديل
n = db.add_member("صاحب ملاحظة", "3", "حديد", 30, 50, 50, gender="ذكر", note="  عنده إصابة بالكتف  ")
mid, uid = n["member_id"], n["device_uid"]
assert db.get_member(mid)["note"] == "عنده إصابة بالكتف"
r = db.record_attendance(uid, at(9, 0, 5))
assert r["note"] == "عنده إصابة بالكتف" and r["status"] == "ok"
r2 = db.record_attendance(uid, at(9, 1))                          # بصمة مكررة: الملاحظة بتضل تظهر
assert r2["duplicate"] and r2["note"] == "عنده إصابة بالكتف"
plain = db.add_member("بدون ملاحظة", "4", "حديد", 30, 10, 10, gender="ذكر")
assert db.get_member(plain["member_id"])["note"] == ""
assert db.record_attendance(plain["device_uid"], at(9, 5))["note"] == ""
assert db.record_attendance(98765, at(9, 6))["note"] == ""        # بصمة مجهولة
db.renew_subscription(mid, 30, 50, 50, note="تذكّر: يدفع المتبقي")
assert db.get_member(mid)["note"] == "تذكّر: يدفع المتبقي"
db.renew_subscription(mid, 30, 50, 50)                            # note=None: بدون تغيير
assert db.get_member(mid)["note"] == "تذكّر: يدفع المتبقي"
db.renew_subscription(mid, 30, 50, 50, note="")                   # فاضية: بتمسح الملاحظة
assert db.get_member(mid)["note"] == ""
db.update_member(mid, "صاحب ملاحظة", "3", note="ملاحظة جديدة")
assert db.get_member(mid)["note"] == "ملاحظة جديدة"
db.update_member(mid, "صاحب ملاحظة", "33")                        # بدون note: ما بتتغير
assert db.get_member(mid)["note"] == "ملاحظة جديدة" and db.get_member(mid)["phone"] == "33"
expect_error(lambda: db.update_member(mid, "x", "", note="ن" * 501), "طويلة")
expect_error(lambda: db.add_member("طويلة", "", "حديد", 1, 1, 1, note="ن" * 501), "طويلة")
# تجديد فاشل ما بيغيّر الملاحظة (rollback)
expect_error(lambda: db.renew_subscription(mid, 30, 10, 99, note="ما لازم تنحفظ"))
assert db.get_member(mid)["note"] == "ملاحظة جديدة"
print("4) notes ok")

# 5) سجل الحضور بالوقت بالضبط + فلترة القسم
staff_uid = db.add_staff("موظف", "", "مدرب")["device_uid"]
fem = db.add_member("نسائية", "5", "ايروبيك", 30, 20, 20, gender="أنثى")
db.record_attendance(staff_uid, at(8, 0, 0))
db.record_attendance(fem["device_uid"], at(10, 30, 45))
log_m = db.attendance_log(gender="ذكر")
log_f = db.attendance_log(gender="أنثى")
log_all = db.attendance_log(include_staff=True)
names_m = [x["name"] for x in log_m]; names_f = [x["name"] for x in log_f]
assert "صاحب ملاحظة" in names_m and "نسائية" not in names_m and "نسائية" in names_f
assert "موظف" not in names_m and "موظف" not in names_f and "موظف" in [x["name"] for x in log_all]
assert any(x["person_type"] == "unknown" and x["device_uid"] == 98765 for x in log_m + log_f)   # المجهولة بتظهر
first = [x for x in log_m if x["name"] == "صاحب ملاحظة"][0]
assert first["scanned_at"] == f"{db._today().isoformat()} 09:00:05" and first["status"] == "ok"
assert [x["scanned_at"] for x in log_all] == sorted((x["scanned_at"] for x in log_all), reverse=True)
assert sum(1 for x in log_m if x["name"] == "صاحب ملاحظة") == 1      # البصمة المكررة ما بتنسجل
assert db.attendance_log(db._today() - timedelta(days=30)) == []
print("5) attendance log ok")

# 6) إحصائيات الأنواع ولاعبين كل نوع
stats = {x["name"]: x for x in db.sub_type_stats()}
assert set(stats) == {"حديد", "ايروبيك", "بوكسينج", "يوغا"}
exp = db.add_member("منتهي حديد", "6", "حديد", 5, 10, 10, gender="ذكر")["member_id"]
with db.db() as c:
    c.execute("UPDATE subscriptions SET start_date='2020-01-01', end_date='2020-01-06' WHERE member_id=?", (exp,))
st_m = {x["name"]: x for x in db.sub_type_stats(gender="ذكر")}
st_f = {x["name"]: x for x in db.sub_type_stats(gender="أنثى")}
assert st_m["حديد"]["expired_members"] == 1 and st_m["حديد"]["active_members"] == 2
assert st_f["حديد"]["active_members"] == 0 and st_f["ايروبيك"]["active_members"] >= 1
members = db.members_of_sub_type("حديد", gender="ذكر")
assert [x["active"] for x in members] == sorted([x["active"] for x in members], reverse=True)   # الساريين أول
assert members[-1]["name"] == "منتهي حديد" and members[-1]["days_left"] == 0
assert all(x["gender"] == "ذكر" for x in members)
assert "نسائية" not in [x["name"] for x in db.members_of_sub_type("حديد")]
assert db.members_of_sub_type("نوع ما بينعرف") == []
# لاعب بنوعين بيظهر بكل نوع
two = db.add_member("نوعين", "7", gender="ذكر", subscriptions=[
    {"sub_type": "حديد", "days": 30, "price": 10, "paid": 10}, {"sub_type": "بوكسينج", "days": 10, "price": 10, "paid": 10}])["member_id"]
assert two in [x["member_id"] for x in db.members_of_sub_type("حديد")]
assert two in [x["member_id"] for x in db.members_of_sub_type("بوكسينج")]
# تجديد: لاعب واحد بيظهر مرة وحدة بآخر اشتراك
db.renew_subscription(two, 30, 10, 10, sub_type="حديد")
assert [x["member_id"] for x in db.members_of_sub_type("حديد")].count(two) == 1
print("6) type stats ok")

# 7) تغيير نوع اشتراك لاعب
wrong = db.add_member("نوع غلط", "8", "حديد", 30, 30, 30, gender="ذكر")["member_id"]
db.renew_subscription(wrong, 30, 30, 30, sub_type="حديد")          # سلسلة من اشتراكين
before = db.get_member(wrong)["days_left"]
assert db.change_member_sub_type(wrong, "حديد", "ايروبيك") == 2
g = db.get_member(wrong)
assert [x["sub_type"] for x in g["subs"]] == ["ايروبيك"] and g["days_left"] == before
assert {h["sub_type"] for h in db.member_history(wrong)} == {"ايروبيك"} and g["remaining"] == 0
expect_error(lambda: db.change_member_sub_type(wrong, "ايروبيك", "ايروبيك"), "مختلف")
expect_error(lambda: db.change_member_sub_type(wrong, "حديد", "بوكسينج"), "ما عنده")
expect_error(lambda: db.change_member_sub_type(two, "حديد", "بوكسينج"), "أصلاً")
expect_error(lambda: db.change_member_sub_type(wrong, "ايروبيك", "ما في نوع"), "غير صحيح")
expect_error(lambda: db.change_member_sub_type(999999, "حديد", "ايروبيك"), "غير موجود")
db.set_sub_type_active("بوكسينج", False)
expect_error(lambda: db.change_member_sub_type(wrong, "ايروبيك", "بوكسينج"), "موقوف")
db.set_sub_type_active("بوكسينج", True)
assert {x["sub_type"] for x in db.get_member(two)["subs"]} == {"حديد", "بوكسينج"}   # الباقي ما تأثر
print("7) change member type ok")

# 8) ترتيب الأنواع الجديدة بعد الأنواع القديمة
db.add_sub_type("كروس فت")
mixed = db.add_member("مختلط", "9", gender="ذكر", subscriptions=[
    {"sub_type": "كروس فت", "days": 30, "price": 1, "paid": 1}, {"sub_type": "بوكسينج", "days": 30, "price": 1, "paid": 1},
    {"sub_type": "حديد", "days": 30, "price": 1, "paid": 1}])["member_id"]
assert [x["sub_type"] for x in db.get_member(mixed)["subs"]] == ["حديد", "بوكسينج", "كروس فت"]
print("8) type order ok")

# 8b) حذف لاعب نهائياً
import glob, shutil
db.BACKUP_DIR = "test_features_backups"
victim = db.add_member("سيُحذف", "50", gender="ذكر", note="ملاحظة", subscriptions=[
    {"sub_type": "حديد", "days": 30, "price": 100, "paid": 60}, {"sub_type": "بوكسينج", "days": 10, "price": 30, "paid": 30}])
vid, vuid = victim["member_id"], victim["device_uid"]
db.renew_subscription(vid, 30, 40, 40, sub_type="حديد")
db.record_attendance(vuid, at(7, 0)); db.record_attendance(vuid, at(7, 2))      # الثانية مكررة (خلال 5 دقائق)
keeper = db.add_member("بيضل", "51", "حديد", 30, 25, 25, gender="ذكر")["member_id"]
db.record_attendance(db.get_member(keeper)["device_uid"], at(7, 10))
sm = db.member_delete_summary(vid)
assert sm == {"name": "سيُحذف", "device_uid": vuid, "subscriptions": 3, "paid": 130.0, "attendance": 1}, sm
paid_before = db.daily_report()["total_paid"]
n_members_before = len(db.search_members(""))
bk = db.backup_named("before_delete_member")
assert os.path.exists(bk) and os.path.basename(bk).startswith("before_delete_member_") and bk.endswith(".db")
res = db.delete_member(vid)
assert res == sm
assert db.get_member(vid) is None and len(db.search_members("")) == n_members_before - 1
assert "سيُحذف" not in [x["name"] for x in db.search_members("")]
with db.db() as c:
    assert c.execute("SELECT COUNT(*) FROM subscriptions WHERE member_id=?", (vid,)).fetchone()[0] == 0
    assert c.execute("SELECT COUNT(*) FROM attendance WHERE person_type='member' AND person_id=?", (vid,)).fetchone()[0] == 0
    # ما في دفعات يتيمة (بدون اشتراك)
    assert c.execute("SELECT COUNT(*) FROM payments WHERE subscription_id NOT IN (SELECT id FROM subscriptions)").fetchone()[0] == 0
assert db.daily_report()["total_paid"] == paid_before - 130                      # دفعاته انحذفت من الحسابات
assert db.get_member(keeper)["name"] == "بيضل"                                  # غيره ما تأثر
assert db.record_attendance(vuid, at(9, 0))["kind"] == "unknown"                  # بصمته صارت غير معروفة
assert db.attendance_log(gender="ذكر")                                          # السجل بيشتغل بعد الحذف
expect_error(lambda: db.delete_member(vid), "غير موجود")
expect_error(lambda: db.member_delete_summary(999999), "غير موجود")
newm = db.add_member("جديد بعد الحذف", "52", "حديد", 30, 10, 10, gender="ذكر")      # الرقم ممكن يتعاد استخدامه
assert db.get_member(newm["member_id"])["name"] == "جديد بعد الحذف"
# النسخة الاحتياطية بتحتوي اللاعب المحذوف
con = sqlite3.connect(bk); assert con.execute("SELECT COUNT(*) FROM members WHERE name='سيُحذف'").fetchone()[0] == 1; con.close()
shutil.rmtree(db.BACKUP_DIR)
print("8b) delete member ok")
os.remove("test_features.db")

# 9) ترقية قاعدة بيانات قديمة حقيقية: بدون عمود note وبدون جدول sub_types، وفيها نوع اشتراك مش من القائمة
old = "test_legacy.db"
if os.path.exists(old):
    os.remove(old)
con = sqlite3.connect(old)
legacy_schema = db.SCHEMA.replace("    note        TEXT,\n", "")        # نسخة قبل الملاحظات وأنواع الاشتراك
legacy_schema = legacy_schema[:legacy_schema.index("CREATE TABLE IF NOT EXISTS sub_types")] + \
    legacy_schema[legacy_schema.index("CREATE INDEX IF NOT EXISTS idx_att_date"):]
con.executescript(legacy_schema)
con.execute("INSERT INTO members (name, phone, device_uid, created_at) VALUES ('قديم','1',100,'2026-01-01 00:00:00')")
con.execute("INSERT INTO subscriptions (member_id, sub_type, start_date, days, end_date, price, is_renewal, created_at) "
            "VALUES (1,'نوع قديم غريب','2026-01-01',30,'2999-01-01',10,0,'2026-01-01 00:00:00')")
con.commit()
assert "note" not in [r[1] for r in con.execute("PRAGMA table_info(members)")]
assert not con.execute("SELECT name FROM sqlite_master WHERE name='sub_types'").fetchone()
con.close()
db.DB_PATH = old
# قراءة قاعدة قديمة قبل الترقية (نسخة مزامنة قديمة): ما لازم تنكسر
assert db.get_member(1)["note"] == "" and db.get_member(1)["sub_type"] == "نوع قديم غريب"
db.init_db()
types = db.list_sub_types()
assert types[:3] == ["حديد", "ايروبيك", "بوكسينج"] and "نوع قديم غريب" in types
assert db.get_member(1)["note"] == ""
db.update_member(1, "قديم", "1", note="ملاحظة بعد الترقية")
assert db.record_attendance(100, at(12, 0))["note"] == "ملاحظة بعد الترقية"
db.init_db()                                                      # ترقية ثانية: ما بتكرر شي
assert db.list_sub_types() == types
print("9) legacy migration ok")
os.remove(old)

print("\nكل اختبارات الميزات الجديدة نجحت ✅")
