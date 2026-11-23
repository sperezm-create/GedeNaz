"""Carga de configuracion desde variables de entorno (.env).

Ver docs/specs/05-entorno-desarrollo.md para como generar el archivo .env
a partir de .env.example.

Por defecto se lee `.env` de la raiz del repo. Para apuntar a OTRA base sin
tocar ese archivo (ej. la misma base TiDB que usa el proyecto databaseconnect),
definir GEDENAZ_ENV_FILE con el nombre de otro archivo de la raiz:

    GEDENAZ_ENV_FILE=env.tidb python scripts/run_api.py

Con GEDENAZ_ENV_FILE definida NO se lee `.env`, asi nunca se mezclan
credenciales de dos bases distintas.
"""

from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv
import os

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _find_environment_file() -> Path:
    configured = os.getenv("GEDENAZ_ENV_FILE")
    if configured:
        path = Path(configured).expanduser()
        return path if path.is_absolute() else PROJECT_ROOT / path
    project_env = PROJECT_ROOT / ".env"
    if project_env.exists():
        return project_env
    # The repository's earlier working copy kept TiDB settings in env.tidb
    # beside the current project. Reuse it when it is the only nearby match.
    parent = PROJECT_ROOT.parent.parent
    candidates = list(parent.glob("*/*/env.tidb"))
    return candidates[0] if len(candidates) == 1 else project_env


load_dotenv(_find_environment_file())

_TRUE_VALUES = {"1", "true", "yes", "si", "on"}


@dataclass(frozen=True)
class DBConfig:
    host: str
    port: int
    user: str
    password: str
    database: str
    ssl_ca: str | None = None
    # Zona horaria (nombre IANA) en la que se guardan las fechas. TiDB/Aiven
    # trabajan en UTC por defecto: sin esto una venta a las 21:30 en Chile
    # quedaria "al dia siguiente" en el calendario y las estadisticas mensuales.
    time_zone: str = "America/Santiago"
    # Verificar ademas que el nombre del host coincida con el certificado.
    # Desactivado por defecto: es lo que usa databaseconnect y funciona con
    # TiDB Cloud; activar con DB_SSL_VERIFY_IDENTITY=true si se desea.
    ssl_verify_identity: bool = False


def get_db_config() -> DBConfig:
    ssl_ca = os.getenv("DB_SSL_CA") or None
    if ssl_ca and not Path(ssl_ca).is_absolute() and not (PROJECT_ROOT / ssl_ca).exists():
        env_relative_ca = _find_environment_file().parent / ssl_ca
        if env_relative_ca.exists():
            ssl_ca = str(env_relative_ca)
    return DBConfig(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "3306")),
        user=os.getenv("DB_USER", ""),
        password=os.getenv("DB_PASSWORD", ""),
        database=os.getenv("DB_NAME", "gedenaz"),
        ssl_ca=ssl_ca,
        time_zone=os.getenv("DB_TIMEZONE") or "America/Santiago",
        ssl_verify_identity=os.getenv("DB_SSL_VERIFY_IDENTITY", "").strip().lower()
        in _TRUE_VALUES,
    )


def get_cloud_db_config() -> DBConfig:
    """Configuración TiDB existente, con variables DB_* compatibles."""
    config = get_db_config()
    # Older nearby env.tidb files used the now-missing schema name "test".
    # The GedeNaz cloud schema documented and present in TiDB is gedenaz_final.
    if _find_environment_file().name == "env.tidb" and config.database == "test":
        return DBConfig(
            host=config.host, port=config.port, user=config.user,
            password=config.password, database="gedenaz_final", ssl_ca=config.ssl_ca,
            time_zone=config.time_zone,
            ssl_verify_identity=config.ssl_verify_identity,
        )
    return config


def get_local_database_path() -> Path:
    configured = os.getenv("GEDENAZ_LOCAL_DB_PATH")
    path = Path(configured).expanduser() if configured else Path("data/gedenaz_local.sqlite3")
    return path if path.is_absolute() else PROJECT_ROOT / path
