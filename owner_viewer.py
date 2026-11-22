"""owner_viewer.py - تطبيق المالك (عرض فقط) على كمبيوتر المالك

بينزّل آخر نسخة من بيانات الجيم من السحابة ويعرضها: الحضور، اللاعبين، الموظفين، التقرير اليومي.
شغّال حتى لو كمبيوتر الجيم مطفي (بيعرض آخر نسخة مزامنة). ما فيه تعديل ولا كلمات سر.
"""
import json
import os
import sqlite3
import tkinter as tk
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from tkinter import messagebox, ttk

import config
import db
import reports
import sync_common as sc
from gui import common as C

CACHE_DIR = os.path.join(config.APP_DIR, "viewer_cache")
SNAP = os.path.join(CACHE_DIR, "gym_snapshot.db")
META = os.path.join(CACHE_DIR, "snapshot_meta.json")
REFRESH_MS = 60_000
SECTIONS = {"كل الأقسام": None, "شباب": "ذكر", "نساء": "أنثى"}
FILTERS = ("الكل", "ساري", "قرب الانتهاء", "منتهي", "عليه دفع")

db.DB_PATH = SNAP


@contextmanager
def _read_only_db():
    conn = sqlite3.connect(Path(SNAP).resolve().as_uri() + "?mode=ro", uri=True, timeout=5)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


db.db = _read_only_db           # كل دوال db.py بتقرأ من النسخة المحمّلة وللقراءة فقط


# ---------------------------------------------------------------- سحب البيانات
def cached_status():
    try:
        with open(META, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def pull():
    """بينزّل آخر نسخة إذا تغيّرت. بيرجع status. بيرمي SyncError إذا فشل (والواجهة بتعرض آخر نسخة محفوظة)."""
    s = sc.settings()
    raw = sc.download(s, sc.STATUS_OBJECT)
    if raw is None:
        raise sc.SyncError("ما في بيانات بالسحابة بعد. شغّل SyncAgent على كمبيوتر الجيم أول.")
    status = json.loads(raw)
    os.makedirs(CACHE_DIR, exist_ok=True)
    local = cached_status() or {}
    if not os.path.exists(SNAP) or local.get("db_sha") != status.get("db_sha"):
        blob = sc.download(s, sc.DB_OBJECT)
        if blob is None:
            raise sc.SyncError("ملف البيانات مش موجود بالسحابة.")
        data = sc.decrypt(blob, s["SYNC_PASSPHRASE"])
        tmp = SNAP + ".tmp"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, SNAP)
    with open(META, "w", encoding="utf-8") as f:
        json.dump(status, f)
    return status


# ---------------------------------------------------------------- مساعدات
def _attendance(day, gender):
    with db.db() as c:
        rows = c.execute(
            "SELECT a.scanned_at, a.person_type, a.status, a.direction, a.device_uid, "
            "COALESCE(m.name, s.name) AS name FROM attendance a "
            "LEFT JOIN members m ON a.person_type='member' AND m.id=a.person_id "
            "LEFT JOIN staff s ON a.person_type='staff' AND s.id=a.person_id "
            "WHERE a.scan_date=? AND (? IS NULL OR a.person_type<>'member' OR m.gender=?) "
            "ORDER BY a.scanned_at DESC, a.id DESC", (day.isoformat(), gender, gender)).fetchall()
    return [dict(r) for r in rows]


def parse_day(text):
    try:
        return date.fromisoformat(text.strip().translate(reports._DIGITS))
    except ValueError:
        raise ValueError("اكتب التاريخ بهالشكل: 2026-11-08") from None


def money(x):
    return f"{x:g} {config.CURRENCY}".strip()


def _button(parent, text, command, color=None, **kw):
    return tk.Button(parent, text=text, command=command, font=C.font(12, True),
                     bg=color or C.COLORS["btn"], fg="white", activeforeground="white",
                     relief="flat", cursor="hand2", **kw)


def _entry(parent, var, width=14):
    return tk.Entry(parent, textvariable=var, font=C.font(13), justify="center", relief="flat",
                    bg="white", width=width)


def _tree_frame(parent, columns, height=12):
    frame = tk.Frame(parent, bg=C.COLORS["bg"])
    tree, scroll = C.make_tree(frame, columns, height=height)
    tree.tag_configure("muted", foreground=C.COLORS["muted"])
    tree.tag_configure("in", foreground="#74b9ff")
    tree.tag_configure("out", foreground="#d6a2e8")
    scroll.pack(side="left", fill="y")
    tree.pack(side="right", fill="both", expand=True)
    return frame, tree


# ---------------------------------------------------------------- النوافذ الفرعية
class MemberView(tk.Toplevel):
    COLS = [("type", "النوع", 100, "center"), ("start", "من", 100, "center"),
            ("last", "آخر يوم", 100, "center"), ("days", "المدة", 60, "center"),
            ("price", "السعر", 80, "center"), ("paid", "المدفوع", 80, "center"),
            ("rest", "المتبقي", 80, "center")]

    def __init__(self, parent, member_id):
        super().__init__(parent)
        m = db.get_member(member_id)
        self.title(m["name"])
        self.configure(bg=C.COLORS["bg"], padx=18, pady=14)
        C.center_on(self, parent, 760, 620)
        self.bind("<Escape>", lambda e: self.destroy())
        bg, text, muted = C.COLORS["bg"], C.COLORS["text"], C.COLORS["muted"]
        tag, state = C.sub_state(m)
        sec = db.SECTION_NAMES.get(m["gender"], "—")
        tk.Label(self, text=f"{m['name']}   [{state}]", font=C.font(20, True), bg=bg, fg=text).pack(anchor="e")
        tk.Label(self, text=f"الهاتف: {m['phone'] or '—'}   |   القسم: {sec}   |   رقم الجهاز: {m['device_uid']}",
                 font=C.font(12), bg=bg, fg=muted).pack(anchor="e", pady=(2, 8))
        for x in m["subs"]:
            line = (f"{x['sub_type']}: باقي {x['days_left']} يوم (آخر يوم {x['last_day']})" if x["active"]
                    else f"{x['sub_type']}: منتهي ({x['last_day']})")
            tk.Label(self, text=line, font=C.font(13, True), bg=bg, fg=text).pack(anchor="e")
        tk.Label(self, text=f"الإجمالي {money(m['total_price'])}  |  المدفوع {money(m['total_paid'])}  |  "
                            f"المتبقي {money(m['remaining'])}", font=C.font(14, True), bg=bg,
                 fg="#fbc531" if m["remaining"] > 0 else "#7bed9f").pack(anchor="e", pady=10)
        _button(self, "إغلاق", self.destroy, C.COLORS["cancel"], height=2).pack(side="bottom", fill="x", pady=(8, 0))
        frame, tree = _tree_frame(self, self.COLS, 8)
        frame.pack(fill="both", expand=True)
        for h in db.member_history(member_id):
            last = (date.fromisoformat(h["end_date"]) - timedelta(days=1)).isoformat()
            tree.insert("", "end", tags=("bad" if h["remaining"] > 0 else "ok",),
                        values=(h["sub_type"], h["start_date"], last, h["days"], C.fmt_money(h["price"]),
                                C.fmt_money(h["paid"]), C.fmt_money(h["remaining"])))


class StaffView(tk.Toplevel):
    COLS = [("date", "التاريخ", 110, "center"), ("in", "دخول", 80, "center"),
            ("out", "خروج", 80, "center"), ("worked", "مدة العمل", 110, "center"),
            ("note", "ملاحظة", 140, "center")]

    def __init__(self, parent, staff_id):
        super().__init__(parent)
        s = db.get_staff(staff_id)
        self.title(s["name"])
        self.configure(bg=C.COLORS["bg"], padx=18, pady=14)
        C.center_on(self, parent, 640, 580)
        self.bind("<Escape>", lambda e: self.destroy())
        bg, text = C.COLORS["bg"], C.COLORS["text"]
        tk.Label(self, text=s["name"], font=C.font(20, True), bg=bg, fg=text).pack(anchor="e")
        tk.Label(self, text=f"الوظيفة: {s['job_title'] or '—'}   |   الهاتف: {s['phone'] or '—'}",
                 font=C.font(12), bg=bg, fg=C.COLORS["muted"]).pack(anchor="e", pady=(2, 8))
        hist = db.staff_history(staff_id, 30)
        total = sum(h["worked_minutes"] for h in hist)
        _button(self, "إغلاق", self.destroy, C.COLORS["cancel"], height=2).pack(side="bottom", fill="x", pady=(8, 0))
        tk.Label(self, text=f"إجمالي آخر 30 يوم: {C.fmt_hours(total)} (في {len(hist)} يوم دوام)",
                 font=C.font(13, True), bg=bg, fg="#fbc531").pack(side="bottom", anchor="e", pady=(6, 0))
        frame, tree = _tree_frame(self, self.COLS, 10)
        frame.pack(fill="both", expand=True)
        today = date.today().isoformat()
        for h in hist:
            note = ""
            if h["still_in"]:
                note = "موجود الآن" if h["date"] == today else "ما سجّل خروج"
            tree.insert("", "end", values=(h["date"], h["first_in"] or "—", h["last_out"] or "—",
                                           C.fmt_hours(h["worked_minutes"]) if h["worked_minutes"] else "—", note))


# ---------------------------------------------------------------- التطبيق
class Viewer:
    def __init__(self, root):
        self.root = root
        self.busy = False
        self.error = None
        self.status = cached_status()
        self._timer = None

        C.setup_styles(root)
        root.title("Star Gym — عرض المالك")
        root.geometry("1000x720")
        root.minsize(820, 560)
        root.configure(bg=C.COLORS["bg"])
        style = ttk.Style(root)
        style.configure("TNotebook", background=C.COLORS["bg"], borderwidth=0)
        style.configure("TNotebook.Tab", font=C.font(12, True), padding=(18, 8))

        self.section_var = tk.StringVar(value="كل الأقسام")
        self.day_var = tk.StringVar(value=date.today().isoformat())
        self.rep_day_var = tk.StringVar(value=date.today().isoformat())
        self.search_var = tk.StringVar()
        self.filter_var = tk.StringVar(value=FILTERS[0])
        self.att_sum = tk.StringVar()
        self.mem_sum = tk.StringVar()
        self.staff_sum = tk.StringVar()
        self.status_var = tk.StringVar()

        self._build_top()
        self._build_tabs()
        self.search_var.trace_add("write", lambda *_: self.refresh_members())
        self.filter_var.trace_add("write", lambda *_: self.refresh_members())
        self.section_var.trace_add("write", lambda *_: self.refresh_all())
        self._update_status()
        self.refresh_all()
        self.sync_now()

    @property
    def gender(self):
        return SECTIONS[self.section_var.get()]

    # ------------------------------------------------------------ واجهة
    def _build_top(self):
        bar = tk.Frame(self.root, bg=C.COLORS["panel"])
        bar.pack(fill="x")
        self.lbl_status = tk.Label(bar, textvariable=self.status_var, font=C.font(12, True),
                                   bg=C.COLORS["panel"], fg=C.COLORS["muted"])
        self.lbl_status.pack(side="left", padx=14, pady=10)
        tk.Label(bar, text=config.GYM_NAME, font=C.font(18, True), bg=C.COLORS["panel"],
                 fg=C.COLORS["text"]).pack(side="right", padx=14)
        ttk.Combobox(bar, textvariable=self.section_var, values=list(SECTIONS), state="readonly",
                     font=C.font(12), justify="right", width=12).pack(side="right", padx=6)
        self.btn_refresh = _button(bar, "تحديث الآن", self.sync_now, C.COLORS["btn"], padx=12)
        self.btn_refresh.pack(side="right", padx=6)

    def _build_tabs(self):
        bg = C.COLORS["bg"]
        nb = ttk.Notebook(self.root)
        nb.pack(fill="both", expand=True, padx=12, pady=10)
        tabs = {}
        for key, title in (("att", "الحضور"), ("members", "اللاعبين"), ("staff", "الموظفين"), ("report", "التقرير")):
            tabs[key] = tk.Frame(nb, bg=bg, padx=10, pady=10)
            nb.add(tabs[key], text=title)

        # الحضور
        top = tk.Frame(tabs["att"], bg=bg)
        top.pack(fill="x")
        for label, cmd in (("عرض", self.refresh_att),
                           ("أمس", lambda: self._set_day(self.day_var, date.today() - timedelta(days=1), self.refresh_att)),
                           ("اليوم", lambda: self._set_day(self.day_var, date.today(), self.refresh_att))):
            _button(top, label, cmd, padx=12).pack(side="right", padx=3)
        _entry(top, self.day_var).pack(side="right", padx=8)
        tk.Label(top, text="التاريخ", font=C.font(13), bg=bg, fg=C.COLORS["text"]).pack(side="right")
        tk.Label(tabs["att"], textvariable=self.att_sum, font=C.font(12, True), bg=bg,
                 fg=C.COLORS["muted"]).pack(side="bottom", anchor="e", pady=(6, 0))
        frame, self.att_tree = _tree_frame(tabs["att"], [
            ("time", "الوقت", 90, "center"), ("name", "الاسم", 260, "e"),
            ("kind", "النوع", 140, "center"), ("state", "الحالة", 140, "center")])
        frame.pack(fill="both", expand=True, pady=8)

        # اللاعبين
        top = tk.Frame(tabs["members"], bg=bg)
        top.pack(fill="x")
        tk.Label(top, text="بحث", font=C.font(13), bg=bg, fg=C.COLORS["text"]).pack(side="right")
        tk.Entry(top, textvariable=self.search_var, font=C.font(14), justify="right", relief="flat",
                 bg="white").pack(side="right", fill="x", expand=True, padx=10)
        ttk.Combobox(top, textvariable=self.filter_var, values=FILTERS, state="readonly",
                     font=C.font(12), justify="right", width=14).pack(side="left")
        tk.Label(tabs["members"], textvariable=self.mem_sum, font=C.font(12, True), bg=bg,
                 fg=C.COLORS["muted"]).pack(side="bottom", anchor="e", pady=(6, 0))
        frame, self.mem_tree = _tree_frame(tabs["members"], [
            ("name", "الاسم", 190, "e"), ("phone", "الهاتف", 100, "center"),
            ("type", "النوع", 130, "center"), ("days", "المتبقي", 180, "center"),
            ("state", "الحالة", 95, "center"), ("due", "عليه دفع", 80, "center")])
        frame.pack(fill="both", expand=True, pady=8)
        self.mem_tree.bind("<Double-1>", lambda e: self._open_member())
        self.mem_tree.bind("<Return>", lambda e: self._open_member())

        # الموظفين
        tk.Label(tabs["staff"], textvariable=self.staff_sum, font=C.font(12, True), bg=bg,
                 fg=C.COLORS["muted"]).pack(side="bottom", anchor="e", pady=(6, 0))
        frame, self.staff_tree = _tree_frame(tabs["staff"], [
            ("name", "الاسم", 190, "e"), ("job", "الوظيفة", 110, "center"),
            ("state", "الحالة اليوم", 110, "center"), ("first", "أول دخول", 80, "center"),
            ("last", "آخر خروج", 80, "center"), ("worked", "مدة العمل", 100, "center")])
        frame.pack(fill="both", expand=True, pady=8)
        self.staff_tree.bind("<Double-1>", lambda e: self._open_staff())
        self.staff_tree.bind("<Return>", lambda e: self._open_staff())

        # التقرير
        top = tk.Frame(tabs["report"], bg=bg)
        top.pack(fill="x")
        _button(top, "نسخ النص", self._copy_report, C.COLORS["panel"], padx=12).pack(side="left")
        for label, cmd in (("عرض", self.refresh_report),
                           ("أمس", lambda: self._set_day(self.rep_day_var, date.today() - timedelta(days=1), self.refresh_report)),
                           ("اليوم", lambda: self._set_day(self.rep_day_var, date.today(), self.refresh_report))):
            _button(top, label, cmd, padx=12).pack(side="right", padx=3)
        _entry(top, self.rep_day_var).pack(side="right", padx=8)
        tk.Label(top, text="تاريخ التقرير", font=C.font(13), bg=bg, fg=C.COLORS["text"]).pack(side="right")
        frame = tk.Frame(tabs["report"], bg=bg)
        frame.pack(fill="both", expand=True, pady=8)
        self.report_text = tk.Text(frame, font=C.font(13), wrap="word", bg=C.COLORS["panel"],
                                   fg=C.COLORS["text"], relief="flat", padx=14, pady=12)
        self.report_text.tag_configure("rtl", justify="right")
        scroll = tk.Scrollbar(frame, command=self.report_text.yview)
        self.report_text.configure(yscrollcommand=scroll.set)
        scroll.pack(side="left", fill="y")
        self.report_text.pack(side="right", fill="both", expand=True)

    @staticmethod
    def _set_day(var, day, then):
        var.set(day.isoformat())
        then()

    # ------------------------------------------------------------ المزامنة
    def sync_now(self):
        if self.busy:
            return
        if self._timer is not None:
            self.root.after_cancel(self._timer)
            self._timer = None
        self.busy = True
        self.btn_refresh.config(state="disabled")
        C.run_in_thread(self.root, pull, self._pulled)

    def _pulled(self, status, error):
        self.busy = False
        self.btn_refresh.config(state="normal")
        self.error = str(error) if error is not None else None
        if status is not None:
            self.status = status
        self._update_status()
        if error is None:
            self.refresh_all()
        self._timer = self.root.after(REFRESH_MS, self.sync_now)

    def _update_status(self):
        st = self.status
        if st is None:
            self.status_var.set("● لا توجد بيانات بعد" + (f" — {self.error}" if self.error else ""))
            self.lbl_status.config(fg="#ff6b81")
            return
        upd = datetime.fromisoformat(st["updated_utc"])
        local = upd.astimezone().strftime("%Y-%m-%d %H:%M")
        age = (datetime.now(timezone.utc) - upd).total_seconds()
        if self.error:
            self.status_var.set(f"● لا يوجد اتصال بالإنترنت — عرض آخر نسخة محفوظة (مزامنة الجيم: {local})")
            self.lbl_status.config(fg="#ffa502")
        elif age <= max(180, 3 * st.get("interval", 60)):
            self.status_var.set(f"● كمبيوتر الجيم شغال — آخر مزامنة {local}")
            self.lbl_status.config(fg="#44bd32")
        else:
            self.status_var.set(f"● كمبيوتر الجيم مطفي — آخر بيانات: {local}")
            self.lbl_status.config(fg=C.COLORS["muted"])

    # ------------------------------------------------------------ عرض البيانات
    def refresh_all(self):
        if not os.path.exists(SNAP):
            return
        for fn in (self.refresh_att, self.refresh_members, self.refresh_staff, self.refresh_report):
            try:
                fn()
            except sqlite3.Error as e:                  # النسخة لسا عم تنكتب: بنجرب بالدورة الجاية
                self.status_var.set(f"● تعذر قراءة البيانات مؤقتاً: {e}")

    def refresh_att(self):
        if not os.path.exists(SNAP):
            return
        try:
            day = parse_day(self.day_var.get())
        except ValueError as e:
            messagebox.showwarning("تنبيه", str(e), parent=self.root)
            return
        rows = _attendance(day, self.gender)
        self.att_tree.delete(*self.att_tree.get_children())
        members_ok, expired, unknown = set(), 0, 0
        for r in rows:
            if r["person_type"] == "staff":
                kind, state, tag = "موظف", "خروج" if r["direction"] == "out" else "دخول", \
                    "out" if r["direction"] == "out" else "in"
            elif r["status"] == "ok":
                kind, state, tag = "لاعب", "ساري", "ok"
                members_ok.add(r["device_uid"])
            elif r["status"] == "expired":
                kind, state, tag, expired = "لاعب", "منتهي", "bad", expired + 1
            else:
                kind, state, tag, unknown = "—", "بصمة غير معروفة", "bad", unknown + 1
            self.att_tree.insert("", "end", tags=(tag,),
                                 values=(r["scanned_at"][11:16], r["name"] or f"غير مسجّل #{r['device_uid']}", kind, state))
        self.att_sum.set(f"لاعبين حضروا: {len(members_ok)}   |   بصمات منتهية: {expired}   |   مجهولة: {unknown}")

    def refresh_members(self):
        if not os.path.exists(SNAP):
            return
        members = db.search_members(self.search_var.get(), gender=self.gender)
        want = self.filter_var.get()
        counts = {"ok": 0, "warn": 0, "bad": 0}
        self.mem_tree.delete(*self.mem_tree.get_children())
        shown = 0
        for m in members:
            tag, state = C.sub_state(m)
            counts[tag] += 1
            if (want == "ساري" and tag != "ok") or (want == "قرب الانتهاء" and tag != "warn") \
                    or (want == "منتهي" and tag != "bad") or (want == "عليه دفع" and m["remaining"] <= 0):
                continue
            shown += 1
            self.mem_tree.insert("", "end", iid=str(m["id"]), tags=(tag,),
                                 values=(m["name"], m["phone"] or "", C.types_text(m), C.days_text(m), state,
                                         C.fmt_money(m["remaining"]) if m["remaining"] > 0 else ""))
        owing = sum(1 for m in members if m["remaining"] > 0)
        self.mem_sum.set(f"المعروض: {shown} من {len(members)}   |   ساري: {counts['ok']}   |   "
                         f"قرب الانتهاء: {counts['warn']}   |   منتهي: {counts['bad']}   |   عليهم دفع: {owing}")

    def refresh_staff(self):
        if not os.path.exists(SNAP):
            return
        rows = db.staff_today()
        text = {"in": "داخل النادي", "out": "خرج", "absent": "ما حضر"}
        tag = {"in": "ok", "out": "", "absent": "muted"}
        keep = self.staff_tree.selection()
        self.staff_tree.delete(*self.staff_tree.get_children())
        counts = {"in": 0, "out": 0, "absent": 0}
        for r in rows:
            counts[r["state"]] += 1
            self.staff_tree.insert("", "end", iid=str(r["id"]), tags=(tag[r["state"]],) if tag[r["state"]] else (),
                                   values=(r["name"], r["job_title"] or "", text[r["state"]], r["first_in"] or "—",
                                           r["last_out"] or "—",
                                           C.fmt_hours(r["worked_minutes"]) if r["worked_minutes"] else "—"))
        if keep and self.staff_tree.exists(keep[0]):
            self.staff_tree.selection_set(keep[0])
        self.staff_sum.set(f"عدد الموظفين: {len(rows)}   |   داخل النادي: {counts['in']}   |   "
                           f"خرجوا: {counts['out']}   |   ما حضروا: {counts['absent']}")

    def refresh_report(self):
        if not os.path.exists(SNAP):
            return
        try:
            day = parse_day(self.rep_day_var.get())
        except ValueError as e:
            messagebox.showwarning("تنبيه", str(e), parent=self.root)
            return
        self.report_text.delete("1.0", "end")
        self.report_text.insert("1.0", reports.build_report_text(day, self.gender))
        self.report_text.tag_add("rtl", "1.0", "end")

    def _copy_report(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(self.report_text.get("1.0", "end").strip())

    def _open_member(self):
        sel = self.mem_tree.selection()
        if sel:
            MemberView(self.root, int(sel[0]))

    def _open_staff(self):
        sel = self.staff_tree.selection()
        if sel:
            StaffView(self.root, int(sel[0]))


def main():
    root = tk.Tk()
    C.apply_icon(root)
    Viewer(root)
    root.mainloop()


if __name__ == "__main__":
    main()
