"""PlanPro — графический интерфейс (tkinter). Запуск: python gui.py"""
import os
import tkinter as tk
from datetime import datetime, timedelta
from tkinter import filedialog, messagebox, ttk

import database
from models import DATETIME_FORMAT
from reports import export_schedule_csv
from scheduler import RULES, build_schedule, evaluate_schedule

BG, PANEL, FIELD = "#202026", "#2d2d34", "#3a3a44"
FG, MUTED, ACCENT = "#e6e6ee", "#9696aa", "#0096ff"
LATE_BG, LATE_FG = "#503030", "#ff9696"
FONT = ("Segoe UI", 10)


def setup_style(root):
    s = ttk.Style(root)
    s.theme_use("clam")
    root.configure(bg=BG)
    s.configure(".", background=BG, foreground=FG, font=FONT, fieldbackground=FIELD)
    s.configure("TLabel", background=BG, foreground=FG)
    s.configure("Muted.TLabel", foreground=MUTED, font=("Segoe UI", 9, "bold"))
    s.configure("Logo.TLabel", foreground=ACCENT, font=("Segoe UI", 22, "bold"))
    s.configure("Penalty.TLabel", foreground="#ff6464", font=("Segoe UI", 11, "bold"))
    s.configure("TButton", background=PANEL, foreground=FG, padding=(12, 7), borderwidth=0, font=("Segoe UI", 10, "bold"))
    s.map("TButton", background=[("active", FIELD)])
    s.configure("Accent.TButton", background="#0078c8")
    s.map("Accent.TButton", background=[("active", "#0090e8")])
    s.configure("Danger.TButton", background="#c83c32")
    s.map("Danger.TButton", background=[("active", "#e04a40")])
    s.configure("TEntry", fieldbackground=FIELD, foreground=FG, insertcolor=FG)
    s.configure("TCombobox", fieldbackground=FIELD, foreground=FG, background=FIELD, arrowcolor=FG)
    s.map("TCombobox", fieldbackground=[("readonly", FIELD)], foreground=[("readonly", FG)],
          background=[("readonly", FIELD)], selectbackground=[("readonly", FIELD)],
          selectforeground=[("readonly", FG)])
    root.option_add("*TCombobox*Listbox.background", FIELD)
    root.option_add("*TCombobox*Listbox.foreground", FG)
    root.option_add("*TCombobox*Listbox.selectBackground", "#0064b4")
    s.configure("TSpinbox", fieldbackground=FIELD, foreground=FG)
    s.configure("Treeview", background="#2d2d34", fieldbackground="#2d2d34", foreground=FG, rowheight=28, borderwidth=0)
    s.configure("Treeview.Heading", background="#19191e", foreground=ACCENT, font=("Segoe UI", 10, "bold"), padding=6)
    s.map("Treeview", background=[("selected", "#0064b4")], foreground=[("selected", "white")])
    s.configure("TFrame", background=BG)
    s.configure("Card.TFrame", background=PANEL)


def make_tree(parent, columns, widths, height=10):
    """columns: [(id, заголовок)], widths: ширины колонок."""
    frame = ttk.Frame(parent)
    tree = ttk.Treeview(frame, columns=[c[0] for c in columns], show="headings", height=height,
                        selectmode="extended")
    for (cid, title), w in zip(columns, widths):
        tree.heading(cid, text=title)
        tree.column(cid, width=w, anchor="w")
    sb = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=sb.set)
    tree.pack(side="left", fill="both", expand=True)
    sb.pack(side="right", fill="y")
    return frame, tree


def run_db(action, *args, **kwargs):
    """Вызов функции БД; ошибка показывается окном, а не роняет приложение."""
    try:
        return True, action(*args, **kwargs)
    except Exception as e:  # ошибки БД, нарушения ограничений и т.п.
        messagebox.showerror("Ошибка", str(e).strip().splitlines()[0] if str(e).strip() else repr(e))
        return False, None


DATE_FORMATS = ("%Y-%m-%d %H:%M", "%d.%m.%Y %H:%M", "%Y-%m-%d", "%d.%m.%Y")


def parse_dt(text, required=True, default_hour=18):
    """Дата и время из текста. Принимает «ГГГГ-ММ-ДД ЧЧ:ММ», «ДД.ММ.ГГГГ ЧЧ:ММ» или только дату
    (тогда время = default_hour:00: для срока конец рабочего дня, для «не ранее» начало)."""
    text = text.strip()
    if not text:
        if required:
            raise ValueError("пустая дата")
        return None
    for fmt in DATE_FORMATS:
        try:
            dt = datetime.strptime(text, fmt)
        except ValueError:
            continue
        return dt if "%H" in fmt else dt.replace(hour=default_hour)
    raise ValueError(f"неверная дата: {text}")


class Dialog(tk.Toplevel):
    def __init__(self, parent, title, size):
        super().__init__(parent)
        self.title(title)
        self.geometry(size)
        self.configure(bg=BG)
        self.transient(parent)
        self.grab_set()

    def field(self, parent, label, row, col=0, width=22):
        ttk.Label(parent, text=label, style="Muted.TLabel", background=PANEL).grid(row=row, column=col, sticky="w", padx=8, pady=(6, 0))
        var = tk.StringVar()
        ttk.Entry(parent, textvariable=var, width=width).grid(row=row + 1, column=col, sticky="w", padx=8, pady=(0, 4))
        return var


# ------------------------------------------------------------------ ресурсы
class ResourceDialog(Dialog):
    def __init__(self, parent):
        super().__init__(parent, "Управление ресурсами", "720x520")
        ttk.Label(self, text="📦 Ресурсы", style="Logo.TLabel", font=("Segoe UI", 14, "bold")).pack(anchor="w", padx=12, pady=8)
        frame, self.tree = make_tree(self, [("id", "№"), ("name", "Название"), ("type", "Тип"), ("desc", "Описание")],
                                     [40, 220, 140, 280])
        frame.pack(fill="both", expand=True, padx=12)
        self.tree.bind("<<TreeviewSelect>>", self.on_select)

        card = ttk.Frame(self, style="Card.TFrame")
        card.pack(fill="x", padx=12, pady=10)
        self.name, self.type, self.desc = (self.field(card, "Название", 0), self.field(card, "Тип", 0, 1),
                                           self.field(card, "Описание", 0, 2))
        btns = ttk.Frame(self)
        btns.pack(fill="x", padx=12, pady=(0, 12))
        ttk.Button(btns, text="➕ Добавить", style="Accent.TButton", command=self.add).pack(side="left", padx=4)
        ttk.Button(btns, text="💾 Сохранить изменения", command=self.save).pack(side="left", padx=4)
        ttk.Button(btns, text="🗑 Удалить", style="Danger.TButton", command=self.delete).pack(side="left", padx=4)
        ttk.Button(btns, text="Закрыть", command=self.destroy).pack(side="right", padx=4)
        self.refresh()

    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        ok, rows = run_db(database.get_resources)
        for r in rows or []:
            self.tree.insert("", "end", iid=str(r.id), values=(r.id, r.name, r.type, r.description))

    def on_select(self, _):
        sel = self.tree.selection()
        if sel:
            _, name, type_, desc = self.tree.item(sel[0], "values")
            self.name.set(name); self.type.set(type_); self.desc.set(desc)

    def add(self):
        if not self.name.get().strip() or not self.type.get().strip():
            return messagebox.showwarning("PlanPro", "Заполните название и тип", parent=self)
        if run_db(database.add_resource, self.name.get().strip(), self.type.get().strip(), self.desc.get())[0]:
            self.refresh()

    def save(self):
        sel = self.tree.selection()
        if not sel:
            return messagebox.showwarning("PlanPro", "Выберите ресурс в списке", parent=self)
        if run_db(database.update_resource, int(sel[0]), self.name.get().strip(), self.type.get().strip(), self.desc.get())[0]:
            self.refresh()

    def delete(self):
        sel = self.tree.selection()
        if sel and messagebox.askyesno("Подтверждение", "Удалить ресурс?", parent=self):
            if run_db(database.delete_resource, int(sel[0]))[0]:
                self.refresh()


# ------------------------------------------------------------------ изделия и операции
class ProductDialog(Dialog):
    def __init__(self, parent):
        super().__init__(parent, "Управление изделиями", "1000x560")
        ttk.Label(self, text="⚙️ Изделия и техпроцесс", style="Logo.TLabel", font=("Segoe UI", 14, "bold")).pack(anchor="w", padx=12, pady=8)
        body = ttk.Frame(self)
        body.pack(fill="both", expand=True, padx=12)

        left = ttk.Frame(body)
        left.pack(side="left", fill="both", padx=(0, 10))
        ttk.Label(left, text="СПИСОК ИЗДЕЛИЙ", style="Muted.TLabel").pack(anchor="w")
        f, self.ptree = make_tree(left, [("id", "№"), ("name", "Название")], [40, 230], height=12)
        f.pack(fill="both", expand=True)
        self.ptree.bind("<<TreeviewSelect>>", self.on_product_select)
        card = ttk.Frame(left, style="Card.TFrame")
        card.pack(fill="x", pady=6)
        self.pname = self.field(card, "Название", 0, width=30)
        self.pdesc = self.field(card, "Описание", 2, width=30)
        row = ttk.Frame(left)
        row.pack(fill="x")
        ttk.Button(row, text="➕ Новое", style="Accent.TButton", command=self.add_product).pack(side="left", padx=2)
        ttk.Button(row, text="💾 Сохранить", command=self.save_product).pack(side="left", padx=2)
        ttk.Button(row, text="🗑", style="Danger.TButton", command=self.del_product).pack(side="left", padx=2)

        right = ttk.Frame(body)
        right.pack(side="left", fill="both", expand=True)
        ttk.Label(right, text="ТЕХНОЛОГИЧЕСКИЙ ПРОЦЕСС (выберите изделие)", style="Muted.TLabel").pack(anchor="w")
        f, self.otree = make_tree(right, [("id", "№"), ("seq", "Порядок"), ("name", "Операция"),
                                          ("min", "Минут"), ("res", "Тип ресурса")], [40, 70, 280, 70, 140], height=12)
        f.pack(fill="both", expand=True)
        card = ttk.Frame(right, style="Card.TFrame")
        card.pack(fill="x", pady=6)
        self.oseq, self.oname = self.field(card, "Порядок", 0, 0, 8), self.field(card, "Операция", 0, 1, 28)
        self.omin, self.ores = self.field(card, "Длительность, мин", 0, 2, 10), self.field(card, "Тип ресурса", 0, 3, 16)
        row = ttk.Frame(right)
        row.pack(fill="x")
        ttk.Button(row, text="➕ Добавить операцию", style="Accent.TButton", command=self.add_op).pack(side="left", padx=2)
        ttk.Button(row, text="🗑 Удалить операцию", style="Danger.TButton", command=self.del_op).pack(side="left", padx=2)
        ttk.Button(self, text="Закрыть", command=self.destroy).pack(side="right", padx=12, pady=10)
        self.refresh_products()

    def current(self):
        sel = self.ptree.selection()
        return int(sel[0]) if sel else None

    def refresh_products(self, keep=None):
        self.ptree.delete(*self.ptree.get_children())
        for p in run_db(database.get_products)[1] or []:
            self.ptree.insert("", "end", iid=str(p.id), values=(p.id, p.name))
        if keep and self.ptree.exists(str(keep)):
            self.ptree.selection_set(str(keep))
        self.refresh_ops()

    def refresh_ops(self):
        self.otree.delete(*self.otree.get_children())
        pid = self.current()
        if pid:
            for o in run_db(database.get_operations, pid)[1] or []:
                self.otree.insert("", "end", iid=str(o.id), values=(o.id, o.seq, o.name, o.duration_min, o.resource_type))

    def on_product_select(self, _):
        pid = self.current()
        if pid:
            for p in run_db(database.get_products)[1] or []:
                if p.id == pid:
                    self.pname.set(p.name); self.pdesc.set(p.description)
        self.refresh_ops()
        n = len(self.otree.get_children())
        self.oseq.set(str(n + 1))

    def add_product(self):
        name = self.pname.get().strip() or "Новое изделие"
        ok, new_id = run_db(database.add_product, name, self.pdesc.get())
        if ok:
            self.refresh_products(new_id)

    def save_product(self):
        pid = self.current()
        if pid and run_db(database.update_product, pid, self.pname.get().strip(), self.pdesc.get())[0]:
            self.refresh_products(pid)

    def del_product(self):
        pid = self.current()
        if pid and messagebox.askyesno("Подтверждение", "Удалить изделие вместе с операциями?", parent=self):
            if run_db(database.delete_product, pid)[0]:
                self.refresh_products()

    def add_op(self):
        pid = self.current()
        if not pid:
            return messagebox.showwarning("PlanPro", "Сначала выберите изделие", parent=self)
        try:
            seq, minutes = int(self.oseq.get()), int(self.omin.get())
        except ValueError:
            return messagebox.showwarning("PlanPro", "Порядок и длительность — целые числа", parent=self)
        if not self.oname.get().strip() or not self.ores.get().strip():
            return messagebox.showwarning("PlanPro", "Укажите операцию и тип ресурса", parent=self)
        if run_db(database.add_operation, pid, seq, self.oname.get().strip(), minutes, self.ores.get().strip())[0]:
            self.oname.set(""); self.omin.set(""); self.ores.set("")
            self.refresh_ops()
            self.oseq.set(str(len(self.otree.get_children()) + 1))

    def del_op(self):
        sel = self.otree.selection()
        if sel and run_db(database.delete_operation, int(sel[0]))[0]:
            self.refresh_ops()


# ------------------------------------------------------------------ заказы
class OrderDialog(Dialog):
    def __init__(self, parent):
        super().__init__(parent, "Управление заказами", "960x600")
        ttk.Label(self, text="📋 Заказы", style="Logo.TLabel", font=("Segoe UI", 14, "bold")).pack(anchor="w", padx=12, pady=8)
        frame, self.tree = make_tree(self, [("id", "№"), ("cust", "Заказчик"), ("prod", "Изделие"), ("qty", "Кол-во"),
                                            ("dl", "Срок до"), ("w", "Вес"), ("es", "Не ранее")],
                                     [40, 170, 210, 70, 140, 50, 140])
        frame.pack(fill="both", expand=True, padx=12)
        self.tree.bind("<Delete>", lambda e: self.delete())
        self.tree.bind("<Control-a>", lambda e: (self.tree.selection_set(self.tree.get_children()), "break")[1])

        card = ttk.Frame(self, style="Card.TFrame")
        card.pack(fill="x", padx=12, pady=10)
        self.cust = self.field(card, "Заказчик", 0)
        ttk.Label(card, text="Изделие", style="Muted.TLabel", background=PANEL).grid(row=0, column=1, sticky="w", padx=8, pady=(6, 0))
        self.prod = tk.StringVar()
        self.cbo = ttk.Combobox(card, textvariable=self.prod, state="readonly", width=24)
        self.cbo.grid(row=1, column=1, sticky="w", padx=8, pady=(0, 4))
        self.qty = self.field(card, "Количество", 0, 2, 8)
        self.deadline = self.field(card, "Срок (ГГГГ-ММ-ДД ЧЧ:ММ или ДД.ММ.ГГГГ)", 2, 0)
        self.weight = self.field(card, "Вес (1–5)", 2, 1, 8)
        self.earliest = self.field(card, "Не ранее (необязательно)", 2, 2)
        self.qty.set("1"); self.weight.set("1")
        self.deadline.set((datetime.now() + timedelta(days=7)).replace(hour=18, minute=0).strftime(DATETIME_FORMAT))

        btns = ttk.Frame(self)
        btns.pack(fill="x", padx=12, pady=(0, 12))
        ttk.Button(btns, text="➕ Добавить заказ", style="Accent.TButton", command=self.add).pack(side="left", padx=4)
        ttk.Button(btns, text="🗑 Удалить выбранные (Del)", style="Danger.TButton", command=self.delete).pack(side="left", padx=4)
        ttk.Label(btns, text="Несколько заказов: Ctrl/Shift + щелчок, Ctrl+A — все", style="Muted.TLabel").pack(side="left", padx=12)
        ttk.Button(btns, text="Закрыть", command=self.destroy).pack(side="right", padx=4)

        self.products = run_db(database.get_products)[1] or []
        self.cbo["values"] = [f"{p.id}. {p.name}" for p in self.products]
        if self.products:
            self.cbo.current(0)
        self.refresh()

    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        for o in run_db(database.get_orders)[1] or []:
            self.tree.insert("", "end", iid=str(o.id), values=(
                o.id, o.customer, o.product_name, o.qty, o.deadline.strftime(DATETIME_FORMAT), o.weight,
                o.earliest_start.strftime(DATETIME_FORMAT) if o.earliest_start else ""))

    def add(self):
        if not self.cust.get().strip():
            return messagebox.showwarning("PlanPro", "Введите заказчика", parent=self)
        if not self.products:
            return messagebox.showwarning("PlanPro", "Сначала создайте изделие", parent=self)
        try:
            qty, weight = int(self.qty.get()), int(self.weight.get())
            deadline = parse_dt(self.deadline.get())
            earliest = parse_dt(self.earliest.get(), required=False, default_hour=9)
        except ValueError:
            return messagebox.showwarning("PlanPro", "Проверьте числа и дату. Формат: 2026-12-30 18:00 или 30.12.2026", parent=self)
        pid = self.products[self.cbo.current()].id
        if run_db(database.add_order, self.cust.get().strip(), pid, qty, deadline, weight, earliest)[0]:
            self.cust.set(""); self.refresh()

    def delete(self):
        ids = [int(i) for i in self.tree.selection()]
        if not ids:
            return messagebox.showwarning("PlanPro", "Выберите заказы для удаления", parent=self)
        question = "Удалить выбранный заказ?" if len(ids) == 1 else f"Удалить выбранные заказы ({len(ids)} шт.)?"
        if messagebox.askyesno("Подтверждение", question, parent=self):
            if run_db(database.delete_orders, ids)[0]:
                self.refresh()


# ------------------------------------------------------------------ главное окно
class MainWindow(tk.Tk):
    COLUMNS = [("order", "Заказ", 200), ("op", "Операция", 260), ("res", "Ресурс", 190),
               ("start", "Начало", 130), ("end", "Конец", 130), ("late", "Просрочка", 90)]

    def __init__(self):
        super().__init__()
        self.title("PlanPro")
        self.geometry("1250x720")
        setup_style(self)

        bar = ttk.Frame(self)
        bar.pack(fill="x", padx=15, pady=12)
        ttk.Label(bar, text="PlanPro", style="Logo.TLabel").pack(side="left", padx=(0, 20))
        for text, dialog in (("📦 Ресурсы", ResourceDialog), ("⚙️ Изделия", ProductDialog), ("📋 Заказы", OrderDialog)):
            ttk.Button(bar, text=text, command=lambda d=dialog: self.open_dialog(d)).pack(side="left", padx=4)
        ttk.Label(bar, text="  Правило:").pack(side="left", padx=(20, 4))
        self.rule = tk.StringVar(value="EDD")
        ttk.Combobox(bar, textvariable=self.rule, values=RULES, state="readonly", width=7).pack(side="left")
        ttk.Label(bar, text="  Начало:").pack(side="left", padx=(14, 4))
        self.start = tk.StringVar(value=datetime.now().strftime(DATETIME_FORMAT))
        ttk.Entry(bar, textvariable=self.start, width=16).pack(side="left")
        ttk.Button(bar, text="▶️ Построить расписание", style="Accent.TButton", command=self.build).pack(side="left", padx=10)
        ttk.Button(bar, text="💾 Экспорт расписания", command=self.export).pack(side="left")
        ttk.Button(bar, text="📁 Создать CSV из БД", command=self.export_data).pack(side="left", padx=10)

        self.summary = ttk.Label(self, text="", style="Penalty.TLabel")
        self.summary.pack(anchor="w", padx=18)
        frame, self.tree = make_tree(self, [(c[0], c[1]) for c in self.COLUMNS], [c[2] for c in self.COLUMNS], height=25)
        frame.pack(fill="both", expand=True, padx=15, pady=10)
        self.tree.tag_configure("late", background=LATE_BG, foreground=LATE_FG)
        self.show_saved()

    def open_dialog(self, dialog_class):
        """Открывает окно справочника; после закрытия обновляет таблицу расписания из БД."""
        self.wait_window(dialog_class(self))
        self.summary.config(text="")      # прежние итоги могли устареть
        self.show_saved()

    def show_saved(self):
        """Показывает последнее расписание, сохранённое в БД."""
        self.tree.delete(*self.tree.get_children())
        ok, rows = run_db(database.get_last_schedule)
        for r in rows or []:
            self.tree.insert("", "end", tags=("late",) if r.is_late else (), values=(
                f"№{r.order_id} {r.customer}", f"{r.seq}. {r.operation_name}", r.resource_name or "—",
                r.start.strftime(DATETIME_FORMAT), r.end.strftime(DATETIME_FORMAT), "ДА" if r.is_late else "нет"))
        if rows:
            self.title(f"PlanPro — расписание по правилу {rows[0].rule}")

    def build(self):
        ok, data = run_db(lambda: (database.get_resources(), database.get_orders(), database.get_all_operations()))
        if not ok:
            return
        resources, orders, ops = data
        for what, d in (("ресурсов", resources), ("заказов", orders), ("операций", ops)):
            if not d:
                return messagebox.showwarning("PlanPro", f"Нет {what}! Добавьте данные в соответствующем разделе.")
        rule = self.rule.get()
        try:
            plan_start = parse_dt(self.start.get(), default_hour=9)
        except ValueError:
            return messagebox.showwarning("PlanPro", "Неверное начало планирования. Формат: 2026-12-01 09:00")
        items = build_schedule(resources, ops, orders, rule, plan_start)
        if not items:
            return messagebox.showwarning("PlanPro", "Расписание пусто: проверьте, что типы ресурсов и операций совпадают.")
        if not run_db(database.save_schedule, items, rule)[0]:
            return
        ev = evaluate_schedule(items, orders)
        self.summary.config(text=(f"💰 Штраф: {ev.total_penalty:.1f} | просрочено заказов: {ev.late_orders} | "
                                  f"макс. просрочка: {ev.max_lateness_h:.1f} ч | конец: {ev.makespan.strftime(DATETIME_FORMAT)}"))
        self.show_saved()

    def export_data(self):
        """Создаёт resources.csv, products.csv, operations.csv, orders.csv из базы в выбранной папке."""
        folder = filedialog.askdirectory(title="Папка для CSV-файлов")
        if not folder:
            return
        ok, counts = run_db(database.export_csv, folder)
        if ok:
            messagebox.showinfo("PlanPro", "Созданы файлы:\n" + "\n".join(f"{n}: {c} строк" for n, c in counts.items())
                                + f"\n\nПапка: {folder}")

    def export(self):
        ok, rows = run_db(database.get_last_schedule)
        if not ok:
            return
        if not rows:
            return messagebox.showinfo("PlanPro", "Расписание пусто — сначала постройте его.")
        path = filedialog.asksaveasfilename(defaultextension=".csv", initialfile="schedule.csv",
                                            filetypes=[("CSV", "*.csv")])
        if path:
            export_schedule_csv(rows, path)
            messagebox.showinfo("PlanPro", f"Расписание выгружено:\n{path}")


def first_setup_dialog() -> bool:
    """Окно первой настройки: спрашивает пароли, создаёт пользователя и базу. True — настройка выполнена."""
    from setup import APP_USER, run_setup
    root = tk.Tk()
    root.title("PlanPro — первая настройка")
    root.geometry("460x470")
    setup_style(root)
    result = {"ok": False}
    vars_ = {k: tk.StringVar(value=v) for k, v in (("host", "localhost"), ("port", "5432"), ("admin", ""), ("app", ""))}

    ttk.Label(root, text="Первая настройка", style="Logo.TLabel", font=("Segoe UI", 16, "bold")).pack(pady=(14, 4))
    ttk.Label(root, text="Нужен запущенный PostgreSQL. Приложение создаст\nпользователя и базу данных.", justify="center").pack()
    form = ttk.Frame(root)
    form.pack(pady=10)
    rows = [("Адрес PostgreSQL", "host", ""), ("Порт", "port", ""),
            ("Пароль пользователя postgres", "admin", "*"), (f"Новый пароль для {APP_USER}", "app", "*")]
    for i, (label, key, show) in enumerate(rows):
        ttk.Label(form, text=label).grid(row=i, column=0, sticky="w", padx=8, pady=6)
        ttk.Entry(form, textvariable=vars_[key], show=show, width=24).grid(row=i, column=1, padx=8, pady=6)

    def go():
        if not vars_["admin"].get() or not vars_["app"].get():
            return messagebox.showwarning("PlanPro", "Введите оба пароля", parent=root)
        status.config(text="")
        ok, msg = run_setup(vars_["host"].get().strip(), vars_["port"].get().strip(),
                            vars_["admin"].get(), vars_["app"].get())
        if ok:
            result["ok"] = True
            root.destroy()
        else:
            status.config(text="❌ " + msg)

    status = ttk.Label(root, text="", foreground="#ff6464", wraplength=400, justify="center",
                       font=("Segoe UI", 10, "bold"))
    status.pack(pady=(0, 4))
    ttk.Button(root, text="Настроить и продолжить", style="Accent.TButton", command=go).pack(pady=8)
    root.mainloop()
    return result["ok"]


def main():
    if not database.DEFAULT_CONFIG.exists() and not os.environ.get("PLANPRO_DB_CONFIG"):
        if not first_setup_dialog():
            return
    print("PlanPro: подключаюсь к базе данных...")
    try:
        database.init_db()      # при старте: создать таблицы / загрузить CSV, если пусто
    except Exception as e:
        msg = database.explain_connect_error(e, "tcm_lab")
        print("\nОШИБКА: не удалось подключиться к базе данных.")
        print(msg)
        print("\nПроверьте: 1) существует ли config/db_config.ini и верный ли в нём пароль;")
        print("2) запущен ли PostgreSQL; 3) создана ли база из db_config.ini (параметр dbname).")
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("PlanPro — ошибка БД", f"{msg}\n\nНастройки подключения: {database.DEFAULT_CONFIG}")
        return
    print("PlanPro: база готова, открываю окно.")
    app = MainWindow()
    app.lift()
    app.attributes("-topmost", True)
    app.after(300, lambda: app.attributes("-topmost", False))
    app.mainloop()


if __name__ == "__main__":
    main()
