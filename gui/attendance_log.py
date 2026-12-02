"""gui/attendance_log.py - سجل الحضور: مين بصّم وبأي وقت بالضبط (لقسم الجلسة: شباب أو نساء)

بصمات الموظفين مش هون (بتظهر بشاشات الموظفين المحمية بكلمة سر). البصمات المكررة خلال دقائق
ما بتنسجل أصلاً، فكل سطر هون هو حضور فعلي.
"""
import tkinter as tk
from datetime import date, timedelta
from tkinter import messagebox

import db
from gui import access
from gui import common as C

COLUMNS = [
    ("time", "الوقت", 110, "center"),
    ("name", "الاسم", 280, "e"),
    ("kind", "النوع", 110, "center"),
    ("state", "الحالة", 180, "center"),
]
REFRESH_MS = 10_000          # تحديث تلقائي لسجل اليوم (عشان البصمات الجديدة تبين لحالها)


class AttendanceLogWindow(access.GatedWindow):
    def __init__(self, parent, gender):
        super().__init__(parent, gender)
        self.title(f"سجل الحضور - {access.SECTION[gender]}")
        self.configure(bg=C.COLORS["bg"], padx=20, pady=14)
        C.center_on(self, parent, 760, 640)
        self.transient(parent)
        self._timer = None

        self.day_var = tk.StringVar(value=date.today().isoformat())
        self.sum_var = tk.StringVar()
        self._build()
        self.refresh()
        self._schedule()
        self.bind("<Escape>", lambda e: self.destroy())

    def _build(self):
        bg, text = C.COLORS["bg"], C.COLORS["text"]
        tk.Label(self, text=f"سجل الحضور — قسم {access.SECTION[self.gender]}", font=C.font(18, True),
                 bg=access.SECTION_COLOR[self.gender], fg="white", pady=8).pack(fill="x", pady=(0, 10))

        top = tk.Frame(self, bg=bg)
        top.pack(fill="x")
        tk.Label(top, text="التاريخ", font=C.font(13), bg=bg, fg=text).pack(side="right")
        entry = tk.Entry(top, textvariable=self.day_var, font=C.font(14), justify="center",
                         relief="flat", bg="white", width=12)
        entry.pack(side="right", padx=10)
        entry.bind("<Return>", lambda e: self.refresh())
        for label, cmd in (("عرض", self.refresh),
                           ("أمس", lambda: self._set_day(date.today() - timedelta(days=1))),
                           ("اليوم", lambda: self._set_day(date.today()))):
            tk.Button(top, text=label, command=cmd, font=C.font(11, True), bg=C.COLORS["btn"],
                      fg="white", relief="flat", cursor="hand2", padx=12).pack(side="right", padx=3)

        # الأزرار والعدّاد أول (تحت) عشان ما ينقصوا بالشاشات الصغيرة
        tk.Button(self, text="إغلاق", command=self.destroy, font=C.font(13, True),
                  bg=C.COLORS["cancel"], fg="white", relief="flat", cursor="hand2", height=2
                  ).pack(side="bottom", fill="x", pady=(8, 0))
        tk.Label(self, textvariable=self.sum_var, font=C.font(12, True), bg=bg,
                 fg=C.COLORS["muted"]).pack(side="bottom", anchor="e", pady=(6, 0))

        frame = tk.Frame(self, bg=bg)
        frame.pack(fill="both", expand=True, pady=8)
        self.tree, scroll = C.make_tree(frame, COLUMNS, height=12)
        scroll.pack(side="left", fill="y")
        self.tree.pack(side="right", fill="both", expand=True)

    # ------------------------------------------------------------ منطق
    def _set_day(self, day):
        self.day_var.set(day.isoformat())
        self.refresh()

    def _parse_day(self):
        raw = self.day_var.get().strip().translate(C._DIGITS)
        try:
            return date.fromisoformat(raw)
        except ValueError:
            raise ValueError("اكتب التاريخ بهالشكل: 2026-11-08") from None

    def refresh(self):
        try:
            day = self._parse_day()
        except ValueError as e:
            messagebox.showwarning("تنبيه", str(e), parent=self)
            return
        rows = db.attendance_log(day, gender=self.gender)
        self.tree.delete(*self.tree.get_children())
        members_ok, expired, unknown = set(), 0, 0
        for r in rows:
            if r["person_type"] == "member" and r["status"] == "ok":
                kind, state, tag = "لاعب", "ساري", "ok"
                members_ok.add(r["member_id"])
            elif r["person_type"] == "member":
                kind, state, tag = "لاعب", "منتهي", "bad"
                expired += 1
            else:
                kind, state, tag = "—", "بصمة غير معروفة", "bad"
                unknown += 1
            name = r["name"] or f"غير مسجّل (رقم {r['device_uid']})"
            self.tree.insert("", "end", tags=(tag,), values=(r["scanned_at"][11:19], name, kind, state))
        self.sum_var.set(f"عدد البصمات: {len(rows)}   |   لاعبين حضروا: {len(members_ok)}   |   "
                         f"اشتراك منتهي: {expired}   |   غير معروفة: {unknown}")

    def _schedule(self):
        self._timer = self.after(REFRESH_MS, self._auto)

    def _auto(self):
        try:
            if self._parse_day() == date.today():       # تحديث تلقائي لسجل اليوم بس
                self.refresh()
        except ValueError:
            pass
        self._schedule()

    def destroy(self):
        if self._timer is not None:
            try:
                self.after_cancel(self._timer)
            except tk.TclError:
                pass
            self._timer = None
        super().destroy()
