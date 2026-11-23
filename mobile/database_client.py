"""Acceso móvil directo a TiDB y SQLite local, sin pasar por HTTP/API."""
from pathlib import Path
import sys

import mysql.connector

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from gedenaz.config import DBConfig, get_cloud_db_config
from gedenaz.data.local_sqlite import LocalProductRepository, LocalSalesRepository, LocalSQLiteStore
from gedenaz.data.product_repository import ProductRepository
from gedenaz.data.sales_repository import SalesRepository
from gedenaz.data.synchronization import (
    TABLES, copy_cloud_to_local, copy_local_to_cloud,
)
from gedenaz.data.database import _mysql_offset
from gedenaz.logic.product_service import ProductService
from gedenaz.logic.sales_service import SalesService

try:
    from build_defaults import DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD
except ImportError:
    DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD = "", 4000, "gedenaz_final", "", ""


class MobileDatabaseClient:
    def __init__(self, local_path, settings=None):
        self.local_store = LocalSQLiteStore(local_path)
        self.mode = "local"
        self.settings = self._resolve_settings(settings or {})
        self._build_services()

    @staticmethod
    def _resolve_settings(overrides):
        defaults = {
            "host": DB_HOST or "gateway01.us-east-1.prod.aws.tidbcloud.com",
            "port": int(DB_PORT or 4000),
            "database": DB_NAME or "gedenaz_final",
            "user": DB_USER or "",
            "password": DB_PASSWORD or "",
        }
        # Desktop development can reuse its configured env.tidb/.env values.
        try:
            desktop = get_cloud_db_config()
            if desktop.user and desktop.password:
                defaults.update({
                    "host": desktop.host, "port": desktop.port,
                    "database": desktop.database, "user": desktop.user,
                    "password": desktop.password,
                })
        except Exception:
            pass
        defaults.update(overrides)
        return defaults

    def _cloud_config(self):
        if not self.settings["user"] or not self.settings["password"]:
            raise RuntimeError(
                "Faltan las credenciales MySQL de TiDB. Configúralas en el engranaje "
                "o incorpóralas a la configuración de compilación del APK."
            )
        ca_path = REPO_ROOT / "mobile" / "assets" / "tidb-ca.pem"
        if not ca_path.exists():
            # Desktop run: use the same CA path that its env.tidb/.env specifies.
            desktop = get_cloud_db_config()
            ca_path = Path(desktop.ssl_ca) if desktop.ssl_ca else ca_path
            if not ca_path.is_absolute():
                ca_path = REPO_ROOT / ca_path
        if not ca_path.exists():
            raise RuntimeError("No se encuentra el certificado CA de TiDB para TLS.")
        return DBConfig(
            host=self.settings["host"], port=int(self.settings["port"]),
            user=self.settings["user"], password=self.settings["password"],
            database=self.settings["database"], ssl_ca=str(ca_path),
            time_zone="America/Santiago",
        )

    def _run_cloud(self, operation):
        config = self._cloud_config()
        try:
            connection = mysql.connector.connect(
                host=config.host, port=config.port, user=config.user,
                password=config.password, database=config.database,
                ssl_ca=config.ssl_ca, ssl_verify_cert=True,
                ssl_verify_identity=config.ssl_verify_identity,
                time_zone=_mysql_offset(config.time_zone), use_pure=True,
                connection_timeout=15,
            )
        except mysql.connector.Error as error:
            raise RuntimeError(f"No se pudo conectar a TiDB: {error}") from error
        try:
            try:
                return operation(connection)
            except mysql.connector.Error as error:
                raise RuntimeError(f"Error consultando TiDB: {error}") from error
        finally:
            connection.close()

    def _build_services(self):
        self.cloud_products = ProductService(
            ProductRepository(connection_runner=self._run_cloud), fallback_on_error=False,
        )
        self.cloud_sales = SalesService(SalesRepository(connection_runner=self._run_cloud))
        self.local_products = ProductService(
            LocalProductRepository(self.local_store), fallback_on_error=False,
        )
        self.local_sales = SalesService(LocalSalesRepository(self.local_store))

    def select_database(self, mode):
        if mode not in {"local", "cloud"}:
            raise ValueError("Selecciona la base local o la base en la nube.")
        self.mode = mode

    def health(self):
        if self.mode == "local":
            self.local_products.list()
            return {"status": "ok"}
        def check(connection):
            cursor = connection.cursor()
            try:
                cursor.execute("SELECT 1")
                cursor.fetchone()
                return {"status": "ok"}
            finally:
                cursor.close()
        return self._run_cloud(check)

    def _products(self):
        return self.local_products if self.mode == "local" else self.cloud_products

    def _sales(self):
        return self.local_sales if self.mode == "local" else self.cloud_sales

    def list_products(self, name="", category=""):
        return self._products().list(name=name, category=category)

    def create_product(self, product):
        return {"id": self._products().create(product)}

    def update_product(self, product_id, product):
        return self._products().update(product_id, product)

    def delete_product(self, product_id):
        return self._products().delete(product_id)

    def list_sales(self):
        return self._sales().list_sales()

    def create_sale(self, items, payment_plan=None):
        return self._sales().create_sale(items, payment_plan)

    def cancel_sale(self, sale_id):
        return self._sales().cancel_sale(sale_id)

    def get_payment_plan(self, sale_id):
        return self._sales().get_payment_plan(sale_id)

    def add_payment(self, sale_id, installment_number, amount):
        return self._sales().add_payment(sale_id, installment_number, amount)

    def stats(self, section, **params):
        methods = {
            "products": self._sales().product_stats,
            "categories": self._sales().category_stats,
            "prices": self._sales().price_stats,
            "sizes": self._sales().size_stats,
            "monthly/history": self._sales().monthly_history_stats,
        }
        if section == "monthly":
            return self._sales().monthly_stats(int(params["year"]), int(params["month"]))
        if section not in methods:
            raise ValueError("Tipo de estadística desconocido.")
        return methods[section]()

    def read_cloud_table(self, table):
        if table not in TABLES:
            raise ValueError("Tabla de TiDB desconocida.")
        def query(connection):
            cursor = connection.cursor(dictionary=True)
            try:
                cursor.execute(f"SELECT * FROM `{table}` ORDER BY id DESC")
                rows = cursor.fetchall()
                return {"columns": list(rows[0]) if rows else [], "rows": rows}
            finally:
                cursor.close()
        return self._run_cloud(query)

    def copy_local_to_cloud(self):
        try:
            return copy_local_to_cloud(self.local_store, self._cloud_config())
        except (mysql.connector.Error, OSError) as error:
            raise RuntimeError(f"No se pudo copiar a TiDB: {error}") from error

    def copy_cloud_to_local(self):
        try:
            return copy_cloud_to_local(self._cloud_config(), self.local_store)
        except (mysql.connector.Error, OSError) as error:
            raise RuntimeError(f"No se pudo cargar TiDB: {error}") from error
