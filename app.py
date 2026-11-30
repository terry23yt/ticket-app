"""GUI (CustomTkinter) + Presenter (MVP)."""
import queue, tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from tkinter import ttk, filedialog, messagebox
import customtkinter as ctk
from models import AppError, EVENT_TYPES, FMT
from repository import Repository
import benchmark


class Form(ctk.CTkToplevel):
    def __init__(self, parent, title, fields):
        super().__init__(parent); self.title(title); self.result = None; self.ent = {}
        for k, label, default in fields:
            ctk.CTkLabel(self, text=label).pack(padx=10, pady=(6, 0), anchor="w")
            e = ctk.CTkEntry(self, width=260); e.insert(0, str(default)); e.pack(padx=10); self.ent[k] = e
        ctk.CTkButton(self, text="OK", command=self.ok).pack(pady=10)
        self.grab_set(); self.wait_window()

    def ok(self): self.result = {k: e.get() for k, e in self.ent.items()}; self.destroy()


class Presenter:
    def __init__(self, view):
        self.v, self.repo = view, Repository()
        self.q: queue.Queue = queue.Queue(); self.pool = ThreadPoolExecutor(4)
        self.v.after(100, self.poll)

    def guard(self, fn, *a):
        try: return fn(*a)
        except AppError as e: messagebox.showerror("Помилка", str(e))

    def background(self, name, fn):
        def task():
            try: self.q.put(("done", name, fn()))
            except AppError as e: self.q.put(("error", name, str(e)))
        self.v.progress.set(0); self.pool.submit(task)

    def poll(self):
        try:
            while True:
                kind, name, data = self.q.get_nowait()
                if kind == "progress": self.v.progress.set(data)
                elif kind == "error": messagebox.showerror("Помилка", data)
                else: self.v.progress.set(1); self.finished(name, data)
        except queue.Empty: pass
        self.v.after(100, self.poll)

    def finished(self, name, data):
        if name == "load": self.refresh()
        elif name == "overlaps":
            messagebox.showinfo("Накладки", "\n".join(f"{a} × {b} ({v})" for a, b, v in data) or "Накладок немає")
        elif name == "revenue":
            messagebox.showinfo("Виручка", "\n".join(f"{e.name}: {r:.2f}" for e, r in data[:30]) + f"\n\nРазом: {sum(r for _, r in data):.2f}")
        elif name == "bench": messagebox.showinfo("Бенчмарк", data)

    def refresh(self):
        f = self.v
        evs = self.repo.query(f.search.get(), f.type_box.get().replace("всі", ""),
                              f.venue_box.get().replace("всі", ""), f.date.get().strip(),
                              "time" if f.sort_box.get() == "за часом" else "free")
        f.tree.delete(*f.tree.get_children())
        for e in evs:
            f.tree.insert("", "end", iid=e.name, values=(e.name, e.kind, e.venue.name,
                          e.start.strftime(FMT), e.free, e.base_price))
        f.venue_box.configure(values=["всі"] + list(self.repo.venues))

    def selected(self):
        s = self.v.tree.selection()
        if not s: messagebox.showinfo("", "Оберіть подію"); return None
        return s[0]

    # ---- дії ----
    def load(self):
        p = filedialog.askopenfilename(filetypes=[("JSON", "*.json")])
        if p: self.background("load", lambda: self.repo.load(p, lambda x: self.q.put(("progress", "", x))))

    def save(self):
        p = filedialog.asksaveasfilename(defaultextension=".json")
        if p: self.guard(self.repo.save, p)

    def xml(self):
        p = filedialog.asksaveasfilename(defaultextension=".xml")
        if p: self.guard(self.repo.export_revenue_xml, p)

    def event_form(self, old=None):
        types = list(EVENT_TYPES)
        d = Form(self.v, "Подія", [("kind", f"Тип {types}", old.kind if old else "Concert"),
                 ("name", "Назва", old.name if old else ""), ("venue", f"Майданчик {list(self.repo.venues)}", old.venue.name if old else ""),
                 ("start", f"Початок ({FMT})", old.start.strftime(FMT) if old else ""),
                 ("dur", "Тривалість, хв", old.duration if old else 120),
                 ("price", "Базова ціна", old.base_price if old else 300)]).result
        return d

    def add_event(self):
        d = self.event_form()
        if d:
            self.guard(self.repo.add_event, d["kind"], d["name"], d["venue"], d["start"], d["dur"], d["price"]); self.refresh()

    def edit_event(self):
        n = self.selected()
        if not n: return
        old = self.repo.get(n); d = self.event_form(old)
        if d:
            def go():
                self.repo.delete_event(n)
                try: new = self.repo.add_event(d["kind"], d["name"], d["venue"], d["start"], d["dur"], d["price"])
                except AppError: self.repo.events[n] = old; raise
                new.tickets = old.tickets
            self.guard(go); self.refresh()

    def delete_event(self):
        n = self.selected()
        if n: self.guard(self.repo.delete_event, n); self.refresh()

    def add_venue(self):
        d = Form(self.v, "Майданчик", [("n", "Назва", ""), ("s", "Місць", 100)]).result
        if d: self.guard(self.repo.add_venue, d["n"], d["s"]); self.refresh()

    def sell(self):
        n = self.selected()
        if not n: return
        d = Form(self.v, "Продаж", [("seat", "Місце", 1), ("buyer", "Покупець", ""),
                 ("cat", "Пільга (student/child/pensioner/-)", "")]).result
        if d and self.guard(lambda: self.repo.sell(n, d["seat"], d["buyer"], d["cat"])): self.refresh()

    def refund(self):
        n = self.selected()
        d = n and Form(self.v, "Повернення квитка", [("seat", "Місце", 1)]).result
        if d: self.guard(self.repo.refund, n, d["seat"]); self.refresh()

    def overlaps(self): self.background("overlaps", self.repo.overlaps)
    def revenue(self): self.background("revenue", self.repo.revenue)

    def bench(self):
        def go():
            t1, tn = benchmark.run(20000, 1), benchmark.run(20000, 4)
            return f"T1={t1:.3f}с  T4={tn:.3f}с\nS=T1/Tn={t1 / tn:.2f}"
        self.background("bench", go)


class View(ctk.CTk):
    def __init__(self):
        super().__init__(); self.title("Розклад і продаж квитків"); self.geometry("1100x620")
        self.p = Presenter(self)
        bar = ctk.CTkFrame(self); bar.pack(fill="x", padx=8, pady=6)
        self.search = ctk.CTkEntry(bar, placeholder_text="Пошук за назвою", width=170); self.search.pack(side="left", padx=3)
        self.type_box = ctk.CTkComboBox(bar, values=["всі"] + list(EVENT_TYPES), width=120); self.type_box.set("всі"); self.type_box.pack(side="left", padx=3)
        self.venue_box = ctk.CTkComboBox(bar, values=["всі"], width=110); self.venue_box.set("всі"); self.venue_box.pack(side="left", padx=3)
        self.date = ctk.CTkEntry(bar, placeholder_text="YYYY-MM-DD", width=110); self.date.pack(side="left", padx=3)
        self.sort_box = ctk.CTkComboBox(bar, values=["за часом", "за вільними місцями"], width=160); self.sort_box.set("за часом"); self.sort_box.pack(side="left", padx=3)
        ctk.CTkButton(bar, text="Застосувати", width=90, command=self.p.refresh).pack(side="left", padx=3)
        cols = ("Назва", "Тип", "Майданчик", "Початок", "Вільно", "Ціна")
        self.tree = ttk.Treeview(self, columns=cols, show="headings")
        for c in cols: self.tree.heading(c, text=c); self.tree.column(c, width=150)
        self.tree.pack(fill="both", expand=True, padx=8)
        btns = ctk.CTkFrame(self); btns.pack(fill="x", padx=8, pady=6)
        for t, f in [("Завантажити JSON", self.p.load), ("Зберегти JSON", self.p.save), ("XML-звіт", self.p.xml),
                     ("+Подія", self.p.add_event), ("Ред.", self.p.edit_event), ("Видалити", self.p.delete_event),
                     ("+Майданчик", self.p.add_venue), ("Продати", self.p.sell), ("Повернути", self.p.refund),
                     ("Накладки", self.p.overlaps), ("Виручка", self.p.revenue), ("Бенчмарк", self.p.bench)]:
            ctk.CTkButton(btns, text=t, width=80, command=f).pack(side="left", padx=2, pady=2)
        self.progress = ctk.CTkProgressBar(self); self.progress.pack(fill="x", padx=8, pady=(0, 8)); self.progress.set(0)


if __name__ == "__main__":
    View().mainloop()
