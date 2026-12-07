"""gui/subscriptions.py - الاشتراكات: أنواع الاشتراك (إضافة، تعديل الاسم، إيقاف) ولاعبين كل نوع

لقسم الجلسة (شباب أو نساء): الأعداد والقوائم لاعبين هالقسم بس. أنواع الاشتراك نفسها مشتركة بين القسمين.
"""
import tkinter as tk
from tkinter import messagebox

import db
from gui import access
from gui import common as C
from gui.members_list import MemberDetails

TYPE_COLUMNS = [
    ("name", "نوع الاشتراك", 220, "e"),
    ("active", "ساري", 90, "center"),
    ("expired", "منتهي", 90, "center"),
    ("enabled", "الحالة", 110, "center"),
]
MEMBER_COLUMNS = [
    ("name", "الاسم", 230, "e"),
    ("phone", "الهاتف", 120, "center"),
    ("last", "آخر يوم", 110, "center"),
    ("days", "المتبقي", 90, "center"),
    ("state", "الحالة", 110, "center"),
]


def _button(parent, text, command, color, **kw):
    return tk.Button(parent, text=text, command=command, font=C.font(12, True), bg=color,
                     fg="white", activeforeground="white", relief="flat", cursor="hand2", **kw)


class NameDialog(tk.Toplevel):
    """اسم نوع اشتراك (إضافة أو تعديل). result = الاسم أو None."""

    def __init__(self, parent, title, label, initial=""):
        super().__init__(parent)
        self.title(title)
        self.configure(bg=C.COLORS["bg"], padx=24, pady=18)
        self.resizable(False, False)
        C.center_on(self, parent, 460, 250)
        self.transient(parent)
        self.result = None
        self.var = tk.StringVar(value=initial)
        bg, text = C.COLORS["bg"], C.COLORS["text"]
        tk.Label(self, text=label, font=C.font(14, True), bg=bg, fg=text).pack(anchor="e", pady=(0, 10))
        self.entry = tk.Entry(self, textvariable=self.var, font=C.font(15), justify="right",
                              relief="flat", bg="white")
        self.entry.pack(fill="x")
        self.lbl_err = tk.Label(self, text="", font=C.font(12, True), bg=bg, fg="#ff6b81",
                                wraplength=400)
        self.lbl_err.pack(pady=(8, 2))
        btns = tk.Frame(self, bg=bg)
        btns.pack(fill="x", pady=(8, 0))
        btns.columnconfigure((0, 1), weight=1, uniform="b")
        _button(btns, "حفظ", self._submit, C.COLORS["save"], height=2).grid(row=0, column=1, sticky="ew", padx=5)
        _button(btns, "إلغاء", self.destroy, C.COLORS["cancel"], height=2).grid(row=0, column=0, sticky="ew", padx=5)
        self.bind("<Return>", lambda e: self._submit())
        self.bind("<Escape>", lambda e: self.destroy())
        self.entry.focus_set()
        self.entry.select_range(0, "end")

    def _submit(self):
        name = self.var.get().strip()
        if not name:
            self.lbl_err.config(text="اكتب الاسم")
            return
        self.result = name
        self.destroy()


class SubscriptionsWindow(access.GatedWindow):
    def __init__(self, parent, gender, dev=None):
        super().__init__(parent, gender)
        self.dev = dev                   # لحذف بصمة لاعب بيتحذف من تفاصيله
        self.title(f"الاشتراكات - {access.SECTION[gender]}")
        self.configure(bg=C.COLORS["bg"], padx=20, pady=14)
        C.center_on(self, parent, 860, 720)
        self.transient(parent)
        self._types = {}                 # اسم النوع -> بياناته (من sub_type_stats)
        self._details = None
        self.members_title = tk.StringVar(value="اختر نوع اشتراك لتشوف لاعبينه")
        self.members_sum = tk.StringVar()
        self._build()
        self.refresh()
        self.bind("<Escape>", lambda e: self.destroy())

    def _build(self):
        bg, text = C.COLORS["bg"], C.COLORS["text"]
        tk.Label(self, text=f"الاشتراكات — قسم {access.SECTION[self.gender]}", font=C.font(18, True),
                 bg=access.SECTION_COLOR[self.gender], fg="white", pady=8).pack(fill="x", pady=(0, 10))

        # تحت أول (عشان ما ينقص بالشاشات الصغيرة)
        _button(self, "إغلاق", self.destroy, C.COLORS["cancel"], height=2).pack(side="bottom", fill="x", pady=(8, 0))
        tk.Label(self, textvariable=self.members_sum, font=C.font(12, True), bg=bg,
                 fg=C.COLORS["muted"]).pack(side="bottom", anchor="e", pady=(6, 0))

        tk.Label(self, text="أنواع الاشتراك", font=C.font(13, True), bg=bg, fg=text).pack(anchor="e")
        tframe = tk.Frame(self, bg=bg)
        tframe.pack(fill="x", pady=(4, 6))
        self.type_tree, tscroll = C.make_tree(tframe, TYPE_COLUMNS, height=5)
        self.type_tree.tag_configure("muted", foreground=C.COLORS["muted"])
        tscroll.pack(side="left", fill="y")
        self.type_tree.pack(side="right", fill="x", expand=True)
        self.type_tree.bind("<<TreeviewSelect>>", lambda e: self._show_members())

        row = tk.Frame(self, bg=bg)
        row.pack(fill="x", pady=(0, 10))
        row.columnconfigure((0, 1, 2), weight=1, uniform="t")
        _button(row, "إضافة نوع جديد", self._add_type, C.COLORS["save"], height=2
                ).grid(row=0, column=2, sticky="ew", padx=4)
        _button(row, "تعديل اسم النوع", self._rename_type, C.COLORS["btn"], height=2
                ).grid(row=0, column=1, sticky="ew", padx=4)
        self.btn_toggle = _button(row, "إيقاف / تفعيل النوع", self._toggle_type, C.COLORS["panel"], height=2)
        self.btn_toggle.grid(row=0, column=0, sticky="ew", padx=4)

        tk.Label(self, textvariable=self.members_title, font=C.font(13, True), bg=bg, fg=text
                 ).pack(anchor="e")
        mframe = tk.Frame(self, bg=bg)
        mframe.pack(fill="both", expand=True, pady=(4, 0))
        self.member_tree, mscroll = C.make_tree(mframe, MEMBER_COLUMNS, height=8)
        mscroll.pack(side="left", fill="y")
        self.member_tree.pack(side="right", fill="both", expand=True)
        self.member_tree.bind("<Double-1>", lambda e: self._open_member())
        self.member_tree.bind("<Return>", lambda e: self._open_member())

    # ------------------------------------------------------------ البيانات
    def _selected_type(self):
        sel = self.type_tree.selection()
        return sel[0] if sel else None

    def refresh(self, select=None):
        keep = select or self._selected_type()
        self._types = {t["name"]: t for t in db.sub_type_stats(self.gender)}
        self.type_tree.delete(*self.type_tree.get_children())
        for name, t in self._types.items():
            self.type_tree.insert("", "end", iid=name, tags=() if t["enabled"] else ("muted",),
                                  values=(name, t["active_members"], t["expired_members"],
                                          "مفعّل" if t["enabled"] else "موقوف"))
        if keep and self.type_tree.exists(keep):
            self.type_tree.selection_set(keep)
        self._show_members()                 # مباشرة (حدث الاختيار ما بينطلق إذا الاختيار ما تغيّر)

    def _show_members(self):
        name = self._selected_type()
        self.member_tree.delete(*self.member_tree.get_children())
        if not name:
            self.members_title.set("اختر نوع اشتراك لتشوف لاعبينه")
            self.members_sum.set("")
            return
        members = db.members_of_sub_type(name, self.gender)
        self.members_title.set(f"لاعبين «{name}»")
        counts = {"ok": 0, "warn": 0, "bad": 0}
        for m in members:
            if not m["active"]:
                tag, state = "bad", "منتهي"
            elif m["days_left"] <= C.WARN_DAYS:
                tag, state = "warn", "قرب الانتهاء"
            else:
                tag, state = "ok", "ساري"
            counts[tag] += 1
            self.member_tree.insert("", "end", iid=str(m["member_id"]), tags=(tag,),
                                    values=(m["name"], m["phone"] or "", m["last_day"],
                                            m["days_left"] if m["active"] else "—", state))
        self.members_sum.set(f"العدد: {len(members)}   |   ساري: {counts['ok']}   |   "
                             f"قرب الانتهاء: {counts['warn']}   |   منتهي: {counts['bad']}")

    # ------------------------------------------------------------ إدارة الأنواع
    def _need_type(self):
        name = self._selected_type()
        if not name:
            messagebox.showinfo("تنبيه", "اختر نوع اشتراك من القائمة أولاً", parent=self)
        return name

    def _add_type(self):
        dlg = NameDialog(self, "إضافة نوع اشتراك", "اسم نوع الاشتراك الجديد")
        self.wait_window(dlg)
        if not dlg.result:
            return
        try:
            name = db.add_sub_type(dlg.result)
        except ValueError as e:
            messagebox.showwarning("تنبيه", str(e), parent=self)
            return
        self.refresh(select=name)
        messagebox.showinfo("تم", f"انضاف النوع «{name}». بيظهر هلأ بتسجيل اللاعبين والتجديد.", parent=self)

    def _rename_type(self):
        old = self._need_type()
        if not old:
            return
        dlg = NameDialog(self, "تعديل اسم النوع", f"الاسم الجديد للنوع «{old}»", initial=old)
        self.wait_window(dlg)
        if not dlg.result:
            return
        try:
            new = db.rename_sub_type(old, dlg.result)
        except ValueError as e:
            messagebox.showwarning("تنبيه", str(e), parent=self)
            return
        self.refresh(select=new)

    def _toggle_type(self):
        name = self._need_type()
        if not name:
            return
        enable = not self._types[name]["enabled"]
        if not enable and not messagebox.askyesno(
                "إيقاف نوع", f"إيقاف النوع «{name}»؟\nما رح يظهر لتسجيل لاعبين جدد، "
                             "واللاعبين المشتركين فيه بيضلوا بسجلاتهم وبيقدروا يجددوا.", parent=self):
            return
        try:
            db.set_sub_type_active(name, enable)
        except ValueError as e:
            messagebox.showwarning("تنبيه", str(e), parent=self)
            return
        self.refresh(select=name)

    def _open_member(self):
        sel = self.member_tree.selection()
        if not sel:
            return
        if self._details is not None and self._details.winfo_exists():
            self._details.destroy()
        self._details = MemberDetails(self, int(sel[0]), on_change=self.refresh, dev=self.dev)
