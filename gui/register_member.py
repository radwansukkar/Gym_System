"""gui/register_member.py - شاشة تسجيل لاعب جديد (بيانات + اشتراك أو أكتر + دفع + بصمة + ملاحظة)

نوع الاشتراك بيتختار من قائمة منسدلة (متل التجديد): بتختار نوع فبينضاف سطر إله (مدة، سعر، مدفوع)،
وبتقدر تضيف أكتر من نوع وتشيل أي واحد. الأنواع بتنقرأ من قاعدة البيانات (زر "الاشتراكات" بيضيفها).
الجدول فيه تمرير، فمهما كثرت الأنواع ما بيضيع شي. الملاحظة (اختيارية) بتظهر كل ما اللاعب يبصم.
"""
import tkinter as tk
from tkinter import messagebox, ttk

import db
from device import DeviceError
from gui import common as C

DURATIONS = ("30", "90", "180", "365")          # اقتراحات للمدة (بتقدر تكتب أي رقم)
SECTION_COLORS = {"ذكر": "#0984e3", "أنثى": "#c2185b"}
TABLE_HEIGHT = 250                               # ارتفاع جدول الأنواع (بعده بيصير فيه تمرير)


class RegisterMemberWindow(tk.Toplevel):
    def __init__(self, parent, dev, gender):
        super().__init__(parent)
        self.dev = dev
        self.gender = gender                  # قسم الجلسة (ذكر / أنثى): ما بيتغير بالتسجيل
        self.busy = False
        self.types = db.list_sub_types()      # الأنواع المفعّلة (بتتحدّث كل ما انفتحت الشاشة)

        self.title("تسجيل لاعب جديد")
        self.configure(bg=C.COLORS["bg"], padx=24, pady=16)
        self.resizable(False, False)
        C.center_on(self, parent, 800, 830)
        self.transient(parent)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self.name_var = tk.StringVar()
        self.phone_var = tk.StringVar()
        self.note_var = tk.StringVar()
        self.pick_var = tk.StringVar()
        self.total_var = tk.StringVar(value="—")
        self.rows = {}                        # نوع -> {days, price, paid, rest, widgets}
        self._next_row = 1                    # رقم السطر التالي بالجدول (0 = العناوين)
        self._scroll_job = None

        self._build()
        self.name_entry.focus_set()
        self.bind("<Escape>", lambda e: self._on_close())

    # ------------------------------------------------------------ بناء الواجهة
    def _build(self):
        bg, text = C.COLORS["bg"], C.COLORS["text"]
        tk.Label(self, text="تسجيل لاعب جديد", font=C.font(20, True), bg=bg, fg=text
                 ).pack(pady=(0, 10))

        # الأزرار والملاحظات أول (تحت) عشان ما ينقصوا بالشاشات الصغيرة
        btns = tk.Frame(self, bg=bg)
        btns.pack(side="bottom", fill="x", pady=(6, 0))
        btns.columnconfigure((0, 1), weight=1, uniform="b")
        self.btn_save = tk.Button(btns, text="حفظ وتسجيل البصمة", command=self._save,
                                  font=C.font(12, True), bg=C.COLORS["save"], fg="white",
                                  relief="flat", cursor="hand2", height=2)
        self.btn_save.grid(row=0, column=1, sticky="ew", padx=5)
        self.btn_cancel = tk.Button(btns, text="إلغاء", command=self._on_close,
                                    font=C.font(12, True), bg=C.COLORS["cancel"], fg="white",
                                    relief="flat", cursor="hand2", height=2)
        self.btn_cancel.grid(row=0, column=0, sticky="ew", padx=5)
        self.lbl_state = tk.Label(self, text="", font=C.font(12, True), bg=bg, fg="#fbc531",
                                  wraplength=620, justify="center")
        self.lbl_state.pack(side="bottom", pady=(8, 0), fill="x")
        tk.Label(self, textvariable=self.total_var, font=C.font(18, True), bg=bg, fg="#fbc531"
                 ).pack(side="bottom", anchor="e")
        tk.Label(self, text="إجمالي المتبقي", font=C.font(13, True), bg=bg, fg=text
                 ).pack(side="bottom", anchor="e", pady=(8, 0))

        # --- بيانات اللاعب
        form = tk.Frame(self, bg=bg)
        form.pack(fill="x")
        form.columnconfigure(0, weight=1)

        def row(r, label, widget):
            tk.Label(form, text=label, font=C.font(13), bg=bg, fg=text, anchor="e"
                     ).grid(row=r, column=1, sticky="e", padx=(10, 0), pady=6)
            widget.grid(row=r, column=0, sticky="ew", pady=6)
            return widget

        def entry(var):
            return tk.Entry(form, textvariable=var, font=C.font(14), justify="right",
                            relief="flat", bg="white")

        def section_label(p):
            return tk.Label(p, text=f"قسم {db.SECTION_NAMES[self.gender]}", font=C.font(14, True),
                            bg=SECTION_COLORS[self.gender], fg="white", pady=3)

        self.name_entry = row(0, "الاسم", entry(self.name_var))
        row(1, "القسم", section_label(form))
        row(2, "رقم الهاتف", entry(self.phone_var))
        row(3, "ملاحظة (بتظهر عند البصمة)", entry(self.note_var))

        # --- اختيار نوع الاشتراك (قائمة منسدلة)
        picker = tk.Frame(self, bg=bg)
        picker.pack(fill="x", pady=(14, 6))
        tk.Label(picker, text="نوع الاشتراك", font=C.font(13, True), bg=bg, fg=text).pack(side="right")
        self.type_combo = ttk.Combobox(picker, textvariable=self.pick_var, values=self.types,
                                       state="readonly", font=C.font(14), justify="right", width=20)
        self.type_combo.pack(side="right", padx=10)
        self.type_combo.bind("<<ComboboxSelected>>", lambda e: self._add_from_picker())
        tk.Label(picker, text="(بتقدر تضيف أكتر من نوع)", font=C.font(11), bg=bg,
                 fg=C.COLORS["muted"]).pack(side="right", padx=6)

        # --- جدول الأنواع المختارة (مع تمرير)
        holder = tk.Frame(self, bg=C.COLORS["panel"])
        holder.pack(fill="x")
        self.canvas = tk.Canvas(holder, bg=C.COLORS["panel"], highlightthickness=0, height=TABLE_HEIGHT)
        scroll = tk.Scrollbar(holder, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="left", fill="y")
        self.canvas.pack(side="right", fill="both", expand=True)
        self.table = tk.Frame(self.canvas, bg=C.COLORS["panel"], padx=10, pady=8)
        self._table_win = self.canvas.create_window((0, 0), window=self.table, anchor="ne")
        self.canvas.bind("<Configure>", lambda e: self.canvas.coords(self._table_win, e.width, 0))
        self.table.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Enter>", lambda e: self.canvas.bind_all("<MouseWheel>", self._wheel))
        self.canvas.bind("<Leave>", lambda e: self.canvas.unbind_all("<MouseWheel>"))

        headers = ["النوع", "المدة (أيام)", "السعر", "المدفوع", "المتبقي"]
        for i, h in enumerate(headers):
            tk.Label(self.table, text=h, font=C.font(11, True), bg=C.COLORS["panel"],
                     fg=C.COLORS["muted"]).grid(row=0, column=4 - i, padx=6, pady=(0, 4),
                                                sticky="e" if i == 0 else "")

    def _wheel(self, event):
        bbox = self.canvas.bbox("all")
        if bbox and bbox[3] - bbox[1] > self.canvas.winfo_height():
            self.canvas.yview_scroll(int(-event.delta / 120), "units")

    # ------------------------------------------------------------ أسطر الأنواع
    def _refresh_picker(self):
        """القائمة بتعرض الأنواع اللي لسا ما انضافت."""
        self.type_combo.config(values=[t for t in self.types if t not in self.rows])
        self.pick_var.set("")

    def _add_from_picker(self):
        sub_type = self.pick_var.get()
        if sub_type and sub_type not in self.rows:
            self._add_type_row(sub_type)

    def _add_type_row(self, sub_type):
        panel = C.COLORS["panel"]
        r = self._next_row
        self._next_row += 1
        row = {"days": tk.StringVar(value="30"), "price": tk.StringVar(), "paid": tk.StringVar(),
               "rest": tk.StringVar(value="—"), "widgets": []}
        for key in ("price", "paid"):
            row[key].trace_add("write", self._update_remaining)
        label = tk.Label(self.table, text=sub_type, font=C.font(13, True), bg=panel, fg=C.COLORS["text"],
                         anchor="e", width=11)
        days = ttk.Combobox(self.table, textvariable=row["days"], values=DURATIONS, width=6,
                            font=C.font(12), justify="center")
        price = tk.Entry(self.table, textvariable=row["price"], font=C.font(13), justify="center",
                         relief="flat", width=8)
        paid = tk.Entry(self.table, textvariable=row["paid"], font=C.font(13), justify="center",
                        relief="flat", width=8)
        rest = tk.Label(self.table, textvariable=row["rest"], font=C.font(13, True), bg=panel,
                        fg="#fbc531", width=7)
        remove = tk.Button(self.table, text="✕", command=lambda t=sub_type: self._remove_type_row(t),
                           font=C.font(11, True), bg=C.COLORS["bad"], fg="white", relief="flat",
                           cursor="hand2", width=2)
        label.grid(row=r, column=4, padx=6, pady=5, sticky="e")
        days.grid(row=r, column=3, padx=6, pady=5)
        price.grid(row=r, column=2, padx=6, pady=5)
        paid.grid(row=r, column=1, padx=6, pady=5)
        rest.grid(row=r, column=0, padx=6, pady=5)
        remove.grid(row=r, column=5, padx=(10, 0), pady=5)
        row["widgets"] = [label, days, price, paid, rest, remove]
        self.rows[sub_type] = row
        self._refresh_picker()
        price.focus_set()                                     # بيروح عالسعر
        self._cancel_scroll_job()
        self._scroll_job = self.after(50, self._scroll_to_end)  # بينزل للسطر الجديد إذا الجدول طويل
        self._update_remaining()

    def _scroll_to_end(self):
        self._scroll_job = None
        self.canvas.yview_moveto(1.0)

    def _cancel_scroll_job(self):
        job = getattr(self, "_scroll_job", None)
        if job is not None:
            try:
                self.after_cancel(job)
            except tk.TclError:
                pass
            self._scroll_job = None

    def destroy(self):
        self._cancel_scroll_job()           # ما بنخلي مؤقّت شغّال بعد إغلاق النافذة
        super().destroy()

    def _remove_type_row(self, sub_type):
        row = self.rows.pop(sub_type, None)
        if row:
            for w in row["widgets"]:
                w.destroy()
        self._refresh_picker()
        self._update_remaining()

    # ------------------------------------------------------------ منطق
    def _update_remaining(self, *_):
        total, valid = 0.0, True
        for row in self.rows.values():
            try:
                price = C.parse_number(row["price"].get(), "السعر")
                paid = C.parse_number(row["paid"].get() or "0", "المدفوع")
                row["rest"].set(C.fmt_money(price - paid))
                total += price - paid
            except ValueError:
                row["rest"].set("—")
                valid = False
        self.total_var.set(C.fmt_money(total) if self.rows and valid else "—")

    def _collect(self):
        name = self.name_var.get().strip()
        if not name:
            raise ValueError("اكتب اسم اللاعب")
        note = self.note_var.get().strip()
        if len(note) > db.MAX_NOTE_LEN:
            raise ValueError(f"الملاحظة طويلة (أقصى شي {db.MAX_NOTE_LEN} حرف)")
        subs = []
        for sub_type in self.types:                           # بترتيب الأنواع المعروف
            row = self.rows.get(sub_type)
            if row is None:
                continue
            try:
                days = C.parse_number(row["days"].get(), "المدة", integer=True, minimum=1)
                price = C.parse_number(row["price"].get(), "السعر")
                paid = C.parse_number(row["paid"].get() or "0", "المدفوع")
                if paid > price:
                    raise ValueError("المدفوع أكبر من السعر")
            except ValueError as e:
                raise ValueError(f"{sub_type}: {e}") from None
            subs.append({"sub_type": sub_type, "days": days, "price": price, "paid": paid})
        if not subs:
            raise ValueError("اختر نوع اشتراك واحد على الأقل من القائمة")
        return dict(name=name, gender=self.gender, phone=self.phone_var.get().strip(),
                    subscriptions=subs, note=note)

    def _set_busy(self, busy, message=""):
        self.busy = busy
        state = "disabled" if busy else "normal"
        self.btn_save.config(state=state)
        self.btn_cancel.config(state=state)
        self.lbl_state.config(text=message)

    def _save(self):
        if self.busy:
            return
        try:
            data = self._collect()
        except ValueError as e:
            messagebox.showwarning("تنبيه", str(e), parent=self)
            return

        self._set_busy(True, "حط إصبعك على جهاز البصمة 3 مرات حسب تعليمات شاشة الجهاز...")

        def work():
            taken = {uid for uid, _ in self.dev.device_users()}    # أرقام الجهاز (أدمن وغيره)
            uid = db.peek_next_device_uid(taken)
            self.dev.register_user_with_fingerprint(uid)          # بصمة أولاً
            try:
                return db.add_member(device_uid=uid, **data)      # وبعدها الحفظ
            except Exception:
                try:
                    self.dev.delete_user(uid)                      # ما نخلي مستخدم عالق
                except DeviceError:
                    pass
                raise

        C.run_in_thread(self, work, lambda res, err: self._done(data["name"], res, err))

    def _done(self, name, result, error):
        if not self.winfo_exists():
            return
        self._set_busy(False)
        if error is not None:
            messagebox.showerror("ما تم التسجيل", str(error), parent=self)
            return
        messagebox.showinfo("تم", f"تم تسجيل «{name}» بنجاح\nرقمه على الجهاز: {result['device_uid']}",
                            parent=self)
        self.canvas.unbind_all("<MouseWheel>")
        self.destroy()

    def _on_close(self):
        if self.busy:
            return          # ما بنسكر النافذة أثناء تسجيل البصمة
        self.canvas.unbind_all("<MouseWheel>")
        self.destroy()
