"""Persistencia SQLite para el inventario local, sin requerir un servidor MySQL."""
from contextlib import contextmanager
from copy import deepcopy
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
import pickle
import sqlite3

from gedenaz.data.product_repository import InMemoryProductRepository
from gedenaz.data.sales_repository import InMemorySalesRepository, _update_installment_totals


def _as_datetime(value):
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime.combine(value, datetime.min.time())
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            return datetime.combine(date.fromisoformat(value), datetime.min.time())
    return datetime.now()


class LocalSQLiteStore:
    """Stores repository state in a local SQLite file and exchanges SQL-shaped rows."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS gedenaz_state "
                "(state_key TEXT PRIMARY KEY, payload BLOB NOT NULL)"
            )

    def _load(self):
        products = InMemoryProductRepository()
        sales = InMemorySalesRepository(products)
        with sqlite3.connect(self.path) as connection:
            row = connection.execute(
                "SELECT payload FROM gedenaz_state WHERE state_key = 'main'"
            ).fetchone()
        if row:
            state = pickle.loads(row[0])
            products._items = state.get("products", [])
            sales._sales = state.get("sales", [])
        return products, sales

    def _save(self, products, sales):
        payload = pickle.dumps(
            {"products": products._items, "sales": sales._sales},
            protocol=pickle.HIGHEST_PROTOCOL,
        )
        with sqlite3.connect(self.path) as connection:
            connection.execute(
                "INSERT INTO gedenaz_state (state_key, payload) VALUES ('main', ?) "
                "ON CONFLICT(state_key) DO UPDATE SET payload = excluded.payload",
                (payload,),
            )

    @contextmanager
    def repositories(self, save=False):
        products, sales = self._load()
        yield products, sales
        if save:
            self._save(products, sales)

    def export_tables(self):
        products, sales = self._load()
        result = {name: [] for name in ("producto", "venta", "detalle_venta", "plan_pago", "cuota", "abono")}
        for p in sorted(products._items, key=lambda item: item["id"]):
            result["producto"].append({
                "id": p["id"], "nombre": p["nombre"], "categoria": p["categoria"],
                "material": p.get("material", "Sin especificar"), "talla": p.get("talla", "Única"),
                "precio": p["precio"], "stock": p["stock"], "activo": p.get("activo", 1),
                "fecha_creacion": _as_datetime(p.get("fecha_creacion")),
                "fecha_actualizacion": _as_datetime(p.get("fecha_actualizacion", p.get("fecha_creacion"))),
                "fecha_ultimo_ingreso": _as_datetime(p.get("fecha_ultimo_ingreso", p.get("fecha_creacion"))),
            })
        detail_id = plan_id = installment_id = payment_id = 0
        used_detail_ids, used_plan_ids = set(), set()
        used_installment_ids, used_payment_ids = set(), set()
        for sale in sorted(sales._sales, key=lambda item: item["id"]):
            sale_date = _as_datetime(sale.get("fecha"))
            result["venta"].append({
                "id": sale["id"], "fecha": sale_date, "total": sale["total"],
                "anulada": int(bool(sale.get("anulada", False))),
            })
            for item in sale.get("items", []):
                detail_id = item.get("_detail_id")
                if detail_id is None or detail_id in used_detail_ids:
                    detail_id = 1
                    while detail_id in used_detail_ids:
                        detail_id += 1
                used_detail_ids.add(detail_id)
                result["detalle_venta"].append({
                    "id": detail_id, "venta_id": sale["id"], "producto_id": item["product_id"],
                    "codigo_producto": item["codigo_producto"], "nombre_producto": item["nombre_producto"],
                    "categoria_producto": item["categoria_producto"],
                    "material_producto": item.get("material_producto", "Sin especificar"),
                    "talla_producto": item.get("talla_producto", "Única"),
                    "genero_destino": item.get("genero_destino", "No especificado"),
                    "precio_unitario": item["precio_unitario"], "cantidad": item["cantidad"],
                    "subtotal": item["subtotal"],
                })
            plan = sale.get("payment_plan")
            if not plan:
                continue
            plan_id = plan.get("id")
            if plan_id is None or plan_id in used_plan_ids:
                plan_id = 1
                while plan_id in used_plan_ids:
                    plan_id += 1
            used_plan_ids.add(plan_id)
            installments = plan.get("cuotas", [])
            result["plan_pago"].append({
                "id": plan_id, "venta_id": sale["id"], "cantidad_cuotas": len(installments),
                "frecuencia": plan["frecuencia"], "monto_total": plan["monto_total"],
                "primer_vencimiento": plan["primer_vencimiento"],
                "fecha_creacion": _as_datetime(plan.get("fecha_creacion", sale_date)),
            })
            for installment in installments:
                installment_id = installment.get("id")
                if installment_id is None or installment_id in used_installment_ids:
                    installment_id = 1
                    while installment_id in used_installment_ids:
                        installment_id += 1
                used_installment_ids.add(installment_id)
                result["cuota"].append({
                    "id": installment_id, "plan_pago_id": plan_id,
                    "numero": installment["numero"], "monto": installment["monto"],
                    "fecha_vencimiento": installment["fecha_vencimiento"],
                })
                for payment in installment.get("abonos", []):
                    payment_id = payment.get("_id")
                    if payment_id is None or payment_id in used_payment_ids:
                        payment_id = 1
                        while payment_id in used_payment_ids:
                            payment_id += 1
                    used_payment_ids.add(payment_id)
                    result["abono"].append({
                        "id": payment_id, "cuota_id": installment_id,
                        "monto": payment["monto"], "fecha_pago": _as_datetime(payment.get("fecha_pago")),
                    })
        return result

    def import_tables(self, tables):
        products = InMemoryProductRepository()
        products._items = []
        for row in tables["producto"]:
            products._items.append({
                "id": int(row["id"]), "nombre": row["nombre"], "categoria": row["categoria"],
                "material": row.get("material") or "Sin especificar", "talla": row.get("talla") or "Única",
                "precio": Decimal(str(row["precio"])), "stock": int(row["stock"]),
                "activo": int(row.get("activo", 1)), "fecha_creacion": _as_datetime(row.get("fecha_creacion")),
                "fecha_actualizacion": _as_datetime(row.get("fecha_actualizacion", row.get("fecha_creacion"))),
                "fecha_ultimo_ingreso": _as_datetime(row.get("fecha_ultimo_ingreso", row.get("fecha_creacion"))),
            })
        sales_by_id = {}
        for row in tables["venta"]:
            sales_by_id[int(row["id"])] = {
                "id": int(row["id"]), "fecha": _as_datetime(row["fecha"]),
                "total": Decimal(str(row["total"])), "items": [],
                "anulada": bool(row.get("anulada", 0)), "payment_plan": None,
            }
        for row in tables["detalle_venta"]:
            sale = sales_by_id.get(int(row["venta_id"]))
            if sale is not None:
                sale["items"].append({
                    "_detail_id": int(row["id"]),
                    "product_id": int(row["producto_id"]), "codigo_producto": row["codigo_producto"],
                    "nombre_producto": row["nombre_producto"], "categoria_producto": row["categoria_producto"],
                    "material_producto": row.get("material_producto", "Sin especificar"),
                    "talla_producto": row.get("talla_producto", "Única"),
                    "genero_destino": row.get("genero_destino", "No especificado"),
                    "precio_unitario": Decimal(str(row["precio_unitario"])),
                    "cantidad": int(row["cantidad"]), "subtotal": Decimal(str(row["subtotal"])),
                })
        plans_by_id = {}
        for row in tables["plan_pago"]:
            sale = sales_by_id.get(int(row["venta_id"]))
            if sale is None:
                continue
            plan = {
                "id": int(row["id"]), "frecuencia": row["frecuencia"],
                "monto_total": Decimal(str(row["monto_total"])),
                "primer_vencimiento": row["primer_vencimiento"], "cuotas": [],
                "fecha_creacion": _as_datetime(row.get("fecha_creacion")),
            }
            sale["payment_plan"] = plan
            plans_by_id[int(row["id"])] = plan
        installments_by_id = {}
        for row in tables["cuota"]:
            plan = plans_by_id.get(int(row["plan_pago_id"]))
            if plan is None:
                continue
            installment = {
                "id": int(row["id"]), "numero": int(row["numero"]),
                "monto": Decimal(str(row["monto"])), "fecha_vencimiento": row["fecha_vencimiento"],
                "abonos": [],
            }
            plan["cuotas"].append(installment)
            installments_by_id[int(row["id"])] = installment
        for row in tables["abono"]:
            installment = installments_by_id.get(int(row["cuota_id"]))
            if installment is not None:
                installment["abonos"].append({
                    "_id": int(row["id"]),
                    "monto": Decimal(str(row["monto"])), "fecha_pago": _as_datetime(row["fecha_pago"]),
                })
        sales = InMemorySalesRepository(products)
        sales._sales = sorted(sales_by_id.values(), key=lambda item: item["id"])
        for sale in sales._sales:
            if sale["payment_plan"]:
                sale["payment_plan"]["cuotas"].sort(key=lambda item: item["numero"])
                _update_installment_totals(sale["payment_plan"])
        self._save(products, sales)


class LocalProductRepository:
    def __init__(self, store: LocalSQLiteStore):
        self.store = store

    def _call(self, method, *args):
        with self.store.repositories(save=method in {"create", "add_stock_or_create", "update", "adjust_stock", "deactivate"}) as (products, _sales):
            return getattr(products, method)(*args)

    def create(self, product): return self._call("create", product)
    def add_stock_or_create(self, product): return self._call("add_stock_or_create", product)
    def list_active(self, name="", category=""): return self._call("list_active", name, category)
    def get(self, product_id): return self._call("get", product_id)
    def update(self, product_id, product): return self._call("update", product_id, product)
    def adjust_stock(self, product_id, quantity): return self._call("adjust_stock", product_id, quantity)
    def deactivate(self, product_id): return self._call("deactivate", product_id)


class LocalSalesRepository:
    def __init__(self, store: LocalSQLiteStore):
        self.store = store

    def _call(self, method, *args):
        mutating = method in {"create_sale", "cancel_sale", "add_payment"}
        with self.store.repositories(save=mutating) as (_products, sales):
            return deepcopy(getattr(sales, method)(*args))

    def create_sale(self, items, payment_plan=None): return self._call("create_sale", items, payment_plan)
    def list_sales(self): return self._call("list_sales")
    def cancel_sale(self, sale_id): return self._call("cancel_sale", sale_id)
    def add_payment(self, sale_id, installment_number, amount): return self._call("add_payment", sale_id, installment_number, amount)
    def get_payment_plan(self, sale_id): return self._call("get_payment_plan", sale_id)
    def product_stats(self): return self._call("product_stats")
    def category_stats(self): return self._call("category_stats")
    def price_stats(self): return self._call("price_stats")
    def size_stats(self): return self._call("size_stats")
    def monthly_stats(self, year, month): return self._call("monthly_stats", year, month)
    def monthly_history_stats(self): return self._call("monthly_history_stats")
