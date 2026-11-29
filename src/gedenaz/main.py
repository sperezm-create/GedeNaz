"""Punto de entrada: inventario local o gestión de datos de TiDB."""
import tkinter as tk
from tkinter import messagebox

from gedenaz.config import get_cloud_db_config, get_local_database_path
from gedenaz.data.local_sqlite import LocalProductRepository, LocalSalesRepository, LocalSQLiteStore
from gedenaz.data.synchronization import copy_cloud_to_local, copy_local_to_cloud
from gedenaz.logic.product_service import ProductService
from gedenaz.logic.sales_service import SalesService
from gedenaz.ui.cloud_data import CloudDataView
from gedenaz.ui.dashboard import DashboardView

BG = "#f1e9dc"
TEXT = "#3b3329"
MUTED = "#7a6e5d"
ACCENT = "#a8814a"
ACCENT_HOVER = "#8f6d3b"
FONT = "Segoe UI"


class AppController:
    def __init__(self, root):
        self.root = root
        self.root.geometry("1100x700")
        self.root.minsize(900, 560)
        self.local_store = LocalSQLiteStore(get_local_database_path())
        self.cloud_config = get_cloud_db_config()
        self.show_main_menu()

    def _clear(self):
        for widget in self.root.winfo_children():
            widget.destroy()

    def show_main_menu(self):
        self._clear()
        self.root.title("GedeNaz")
        self.root.configure(bg=BG)
        frame = tk.Frame(self.root, bg=BG)
        frame.place(relx=.5, rely=.5, anchor="center")
        tk.Label(frame, text="GedeNaz", font=(FONT, 30, "bold"), bg=BG, fg=TEXT).pack(pady=(0, 5))
        tk.Label(frame, text="¿Qué deseas hacer?", font=(FONT, 12), bg=BG, fg=MUTED).pack(pady=(0, 24))
        self._menu_button(frame, "Inventario local", self.show_local_inventory).pack(fill="x", pady=7, ipady=10)
        self._menu_button(frame, "Datos en la nube", self.show_cloud_menu).pack(fill="x", pady=7, ipady=10)

    def _menu_button(self, parent, text, command):
        button = tk.Button(parent, text=text, command=command, width=34,
                           font=(FONT, 13, "bold"), bg=ACCENT, fg="white",
                           activebackground=ACCENT_HOVER, activeforeground="white",
                           bd=0, relief="flat", cursor="hand2", pady=9)
        button.bind("<Enter>", lambda _event: button.config(bg=ACCENT_HOVER))
        button.bind("<Leave>", lambda _event: button.config(bg=ACCENT))
        return button

    def show_local_inventory(self):
        try:
            self._clear()
            DashboardView(
                self.root,
                ProductService(LocalProductRepository(self.local_store), fallback_on_error=False),
                on_logout=self.show_main_menu,
                sales_service=SalesService(LocalSalesRepository(self.local_store)),
            )
        except Exception as error:
            messagebox.showerror("Base local no disponible", f"No se pudo abrir la base local.\n\n{error}")

    def show_cloud_menu(self):
        self._clear()
        self.root.title("GedeNaz - Datos en la nube")
        self.root.configure(bg=BG)

        header = tk.Frame(self.root, bg=BG, padx=24, pady=18)
        header.pack(fill="x")
        tk.Button(
            header, text="←  Menú", command=self.show_main_menu,
            font=(FONT, 10, "bold"), bg=ACCENT, fg="white",
            activebackground=ACCENT_HOVER, activeforeground="white", relief="flat",
            bd=0, cursor="hand2", padx=14, pady=9,
        ).pack(side="left")
        title_box = tk.Frame(header, bg=BG)
        title_box.pack(side="left", padx=18)
        tk.Label(title_box, text="Datos en la nube", font=(FONT, 22, "bold"),
                 bg=BG, fg=TEXT).pack(anchor="w")
        tk.Label(title_box, text="Consulta TiDB o transfiere información entre la nube y este equipo.",
                 font=(FONT, 10), bg=BG, fg=MUTED, wraplength=490, justify="left").pack(anchor="w", pady=(3, 0))

        endpoint = f"Base de datos configurada en TiDB: {self.cloud_config.database}"
        tk.Label(self.root, text=endpoint, font=(FONT, 9), bg=BG, fg=MUTED,
                 anchor="w", padx=28).pack(fill="x", pady=(0, 8))

        cards = tk.Frame(self.root, bg=BG, padx=24, pady=4)
        cards.pack(fill="both", expand=True)
        self._cloud_action_card(
            cards, "Consultar datos", "Ver productos, ventas y pagos guardados actualmente en TiDB.",
            "Abrir consulta", self.consult_cloud,
        )
        self._cloud_action_card(
            cards, "Enviar datos locales a TiDB",
            "Reemplaza la información actual de TiDB con una copia del inventario local.",
            "Reemplazar TiDB", self.local_to_cloud,
        )
        self._cloud_action_card(
            cards, "Descargar datos de TiDB",
            "Reemplaza la información local de este equipo con una copia de TiDB.",
            "Cargar en este equipo", self.cloud_to_local,
        )

    def _cloud_action_card(self, parent, title, description, action_text, command):
        card = tk.Frame(parent, bg="white", padx=18, pady=13,
                        highlightbackground="#e7d7bf", highlightthickness=1)
        card.pack(fill="x", pady=7)
        text = tk.Frame(card, bg="white")
        text.pack(side="left", fill="both", expand=True, padx=(0, 14))
        tk.Label(text, text=title, font=(FONT, 12, "bold"), bg="white", fg=TEXT).pack(anchor="w")
        tk.Label(text, text=description, font=(FONT, 9), bg="white", fg=MUTED,
                 wraplength=410, justify="left").pack(anchor="w", pady=(4, 0))
        tk.Button(card, text=action_text, command=command, font=(FONT, 9, "bold"),
                  bg=ACCENT, fg="white", activebackground=ACCENT_HOVER,
                  activeforeground="white", relief="flat", bd=0,
                  cursor="hand2", padx=13, pady=9, width=20).pack(side="right")

    def consult_cloud(self):
        CloudDataView(self.root, self.cloud_config, on_back=self.show_main_menu)

    @staticmethod
    def _counts_text(counts):
        labels = {
            "producto": "Productos", "venta": "Ventas", "detalle_venta": "Detalle de ventas",
            "plan_pago": "Planes de pago", "cuota": "Cuotas", "abono": "Abonos",
        }
        return "\n".join(f"{labels.get(table, table)}: {count}" for table, count in counts.items())

    def local_to_cloud(self):
        confirmed = messagebox.askyesno(
            "Confirmar reemplazo de TiDB",
            "Se reemplazarán todos los productos, ventas, boletas, planes de pago, cuotas y abonos de TiDB con los datos locales. Los productos eliminados sin ventas se borrarán; los asociados a ventas se conservarán inactivos para mantener el historial.\n\n¿Continuar?",
            icon="warning",
        )
        if not confirmed:
            return
        try:
            counts = copy_local_to_cloud(self.local_store, self.cloud_config)
            messagebox.showinfo("Copia completada", "TiDB ahora contiene los datos locales:\n\n" + self._counts_text(counts))
        except Exception as error:
            messagebox.showerror("No se pudo copiar a TiDB", str(error))

    def cloud_to_local(self):
        confirmed = messagebox.askyesno(
            "Confirmar reemplazo local",
            "Se reemplazarán todos los datos locales con los datos actuales de TiDB.\n\n¿Continuar?",
            icon="warning",
        )
        if not confirmed:
            return
        try:
            counts = copy_cloud_to_local(self.cloud_config, self.local_store)
            messagebox.showinfo("Copia completada", "La base local ahora contiene los datos de TiDB:\n\n" + self._counts_text(counts))
        except Exception as error:
            messagebox.showerror("No se pudo cargar TiDB", str(error))


def main() -> None:
    root = tk.Tk()
    AppController(root)
    root.mainloop()


if __name__ == "__main__":
    main()
