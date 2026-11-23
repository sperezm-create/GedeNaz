"""Consulta de solo lectura a las tablas alojadas en TiDB."""
import tkinter as tk
from tkinter import ttk

from gedenaz.data.synchronization import TABLES, read_table


TABLE_LABELS = {
    "producto": "Productos",
    "venta": "Ventas",
    "detalle_venta": "Detalle de ventas",
    "plan_pago": "Planes de pago",
    "cuota": "Cuotas",
    "abono": "Abonos",
}
LABEL_TABLES = {label: table for table, label in TABLE_LABELS.items()}


class CloudDataView:
    def __init__(self, root, cloud_config, on_back=None):
        self.window = tk.Toplevel(root)
        self.window.title("GedeNaz - Consulta de datos en TiDB")
        self.window.geometry("1080x650")
        self.window.minsize(760, 460)
        self.config = cloud_config
        self.on_back = on_back or (lambda: None)
        self.window.configure(bg="#f1e9dc")
        style = ttk.Style(self.window)
        style.configure("Cloud.Treeview", rowheight=30, font=("Segoe UI", 10))
        style.configure("Cloud.Treeview.Heading", font=("Segoe UI", 10, "bold"))

        header = tk.Frame(self.window, bg="#f1e9dc", padx=18, pady=14)
        header.pack(fill="x")
        back = tk.Button(
            header, text="←  Menú", command=self._back,
            font=("Segoe UI", 10, "bold"), bg="#8a6b3b", fg="white",
            activebackground="#72572f", activeforeground="white",
            relief="flat", bd=0, cursor="hand2", padx=14, pady=9,
        )
        back.pack(side="left")
        title_box = tk.Frame(header, bg="#f1e9dc")
        title_box.pack(side="left", padx=18)
        tk.Label(title_box, text="Consulta de datos en la nube", font=("Segoe UI", 19, "bold"),
                 bg="#f1e9dc", fg="#3b3329").pack(anchor="w")
        tk.Label(title_box, text="Revisa la información actual guardada en TiDB.",
                 font=("Segoe UI", 10), bg="#f1e9dc", fg="#7a6e5d").pack(anchor="w", pady=(2, 0))

        controls = tk.Frame(self.window, bg="white", padx=16, pady=14,
                            highlightbackground="#e7d7bf", highlightthickness=1)
        controls.pack(fill="x", padx=18, pady=(2, 12))
        tk.Label(controls, text="Información a consultar", font=("Segoe UI", 10, "bold"),
                 bg="white", fg="#3b3329").pack(side="left", padx=(0, 12))
        self.table = tk.StringVar(value=TABLE_LABELS["producto"])
        selector = ttk.Combobox(controls, textvariable=self.table,
                                values=tuple(TABLE_LABELS.values()), state="readonly", width=24)
        selector.pack(side="left", padx=(0, 10), ipady=4)
        selector.bind("<<ComboboxSelected>>", lambda _event: self.refresh())
        tk.Button(controls, text="Actualizar consulta", command=self.refresh,
                  font=("Segoe UI", 10, "bold"), bg="#a8814a", fg="white",
                  activebackground="#8f6d3b", activeforeground="white",
                  relief="flat", bd=0, cursor="hand2", padx=16, pady=8).pack(side="left")

        table_frame = tk.Frame(self.window, bg="white", padx=8, pady=8)
        table_frame.pack(fill="both", expand=True, padx=18, pady=(0, 8))
        self.tree = ttk.Treeview(table_frame, show="headings", style="Cloud.Treeview")
        vertical = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview)
        horizontal = ttk.Scrollbar(table_frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        table_frame.grid_rowconfigure(0, weight=1)
        table_frame.grid_columnconfigure(0, weight=1)

        self.message = tk.Label(self.window, text="", font=("Segoe UI", 9),
                                bg="#f1e9dc", fg="#7a6e5d", anchor="w",
                                wraplength=1000, padx=20, pady=7)
        self.message.pack(fill="x")
        self.window.bind("<Configure>", self._resize_status)
        self.window.protocol("WM_DELETE_WINDOW", self._close)
        self.refresh()

    def _back(self):
        self.window.destroy()
        self.on_back()

    def _close(self):
        self.window.destroy()

    def _resize_status(self, event):
        if event.widget is self.window:
            self.message.configure(wraplength=max(event.width - 40, 360))

    def refresh(self):
        try:
            columns, rows = read_table(self.config, LABEL_TABLES[self.table.get()])
            self.tree.delete(*self.tree.get_children())
            self.tree.configure(columns=columns)
            for column in columns:
                title = column.replace("_", " ").capitalize()
                self.tree.heading(column, text=title)
                self.tree.column(column, width=150, minwidth=90, stretch=True)
            for row in rows:
                self.tree.insert("", "end", values=tuple(str(value) for value in row.values()))
            self.message.config(text=f"{len(rows)} registros encontrados · Vista de solo lectura", fg="#7a6e5d")
        except Exception as error:
            self.message.config(text=f"No se pudo consultar TiDB. Revisa la conexión. Detalle: {error}", fg="#a63d2f")
