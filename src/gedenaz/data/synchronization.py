"""Consulta de TiDB y copia completa entre el archivo SQLite local y TiDB."""
from pathlib import Path
import re

import mysql.connector

from gedenaz.config import DBConfig, PROJECT_ROOT
from gedenaz.data.database import _mysql_offset, _resolve_ca_path

TABLES = ("producto", "venta", "detalle_venta", "plan_pago", "cuota", "abono")
DELETE_ORDER = tuple(reversed(TABLES))


def _connect(config: DBConfig, include_database=True):
    options = {
        "host": config.host, "port": config.port, "user": config.user,
        "password": config.password, "time_zone": _mysql_offset(config.time_zone),
        "use_pure": True,
    }
    if include_database:
        options["database"] = config.database
    if config.ssl_ca:
        options.update(ssl_ca=_resolve_ca_path(config.ssl_ca), ssl_verify_cert=True)
        if config.ssl_verify_identity:
            options["ssl_verify_identity"] = True
    return mysql.connector.connect(**options)


def initialize_database(config: DBConfig) -> None:
    """Crea la base y tablas faltantes sin borrar datos existentes."""
    if not re.fullmatch(r"[A-Za-z0-9_]+", config.database):
        raise ValueError("El nombre de la base de datos contiene caracteres no válidos.")
    connection = _connect(config, include_database=False)
    cursor = connection.cursor()
    try:
        cursor.execute(
            f"CREATE DATABASE IF NOT EXISTS `{config.database}` "
            "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
        )
        cursor.execute(f"USE `{config.database}`")
        schema = PROJECT_ROOT / "src/gedenaz/data/schema_cloud.sql"
        sql_text = "\n".join(
            line for line in schema.read_text(encoding="utf-8").splitlines()
            if not line.lstrip().startswith("--")
        )
        statements = [statement.strip() for statement in sql_text.split(";") if statement.strip()]
        for statement in statements:
            clean = statement.strip()
            if clean and not clean.upper().startswith(("CREATE DATABASE", "USE ")):
                cursor.execute(clean)
                if cursor.with_rows:
                    cursor.fetchall()
        connection.commit()
    finally:
        cursor.close()
        connection.close()


def copy_database(source: DBConfig, target: DBConfig) -> dict[str, int]:
    """Reemplaza el contenido del destino por una copia consistente del origen."""
    if (
        source.host.strip().lower() == target.host.strip().lower()
        and source.port == target.port
        and source.database == target.database
    ):
        raise ValueError("La base de origen y destino apuntan al mismo lugar; se canceló la copia.")
    source_connection = _connect(source)
    source_cursor = source_connection.cursor(dictionary=True)
    try:
        snapshots = _read_tables(source_cursor)
    finally:
        source_cursor.close()
        source_connection.close()
    return _replace_tables(target, snapshots)


def _read_tables(source_cursor):
    snapshots = {}
    for table in TABLES:
        source_cursor.execute(f"SELECT * FROM `{table}` ORDER BY id")
        snapshots[table] = source_cursor.fetchall()
    return snapshots


def _replace_tables(target: DBConfig, snapshots):
    target_connection = _connect(target)
    target_cursor = target_connection.cursor()
    counts = {}
    try:
        for table in DELETE_ORDER:
            target_cursor.execute(f"DELETE FROM `{table}`")
        for table in TABLES:
            rows = snapshots[table]
            counts[table] = len(rows)
            if not rows:
                continue
            columns = list(rows[0])
            names = ", ".join(f"`{column}`" for column in columns)
            placeholders = ", ".join(["%s"] * len(columns))
            target_cursor.executemany(
                f"INSERT INTO `{table}` ({names}) VALUES ({placeholders})",
                [tuple(row[column] for column in columns) for row in rows],
            )
        target_connection.commit()
        return counts
    except Exception:
        target_connection.rollback()
        raise
    finally:
        target_cursor.close()
        target_connection.close()


def copy_local_to_cloud(local_store, cloud: DBConfig) -> dict[str, int]:
    """Reemplaza TiDB con la copia local, purgando bajas sin historial."""
    snapshots = local_store.export_tables()
    products_with_sales = {
        int(row["producto_id"]) for row in snapshots["detalle_venta"]
    }
    snapshots["producto"] = [
        row for row in snapshots["producto"]
        if int(row.get("activo", 1)) == 1
        or int(row["id"]) in products_with_sales
    ]
    return _replace_tables(cloud, snapshots)


def copy_cloud_to_local(cloud: DBConfig, local_store) -> dict[str, int]:
    """Carga el estado completo actual de TiDB en el archivo SQLite local."""
    source_connection = _connect(cloud)
    source_cursor = source_connection.cursor(dictionary=True)
    try:
        snapshots = _read_tables(source_cursor)
    finally:
        source_cursor.close()
        source_connection.close()
    local_store.import_tables(snapshots)
    return {table: len(snapshots[table]) for table in TABLES}


def read_table(config: DBConfig, table: str):
    if table not in TABLES:
        raise ValueError("Tabla no reconocida.")
    connection = _connect(config)
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute(f"SELECT * FROM `{table}` ORDER BY id DESC")
        rows = cursor.fetchall()
        return (list(rows[0]) if rows else [], rows)
    finally:
        cursor.close()
        connection.close()
