# Guía para probar GedeNaz en tu computador (WSL / Ubuntu)

Configura en `.env` la conexión TiDB (`DB_*`). La base local usa SQLite en `data/gedenaz_local.sqlite3` y no requiere instalar ni iniciar MySQL. La app usa la base **`gedenaz_final`** en TiDB (la base `gedenaz` es del otro proyecto y tiene tablas distintas).

## 1. Instalar (una sola vez)

```bash
sudo apt update && sudo apt install -y python3-full python3-venv python3-tk
cd /mnt/c/Users/Infinite/Desktop/Programas/gedenaz/Finale/finalversion
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## 2. Crear las tablas (una sola vez)

```bash
python scripts/apply_schema.py
python scripts/check_db.py     # debe terminar en: OK: conexion y tablas correctas.
```

Si el SQL Editor de TiDB aún no tiene los CHECK activos, ejecuta allí una vez: `SET GLOBAL tidb_enable_check_constraint = ON;` (antes de crear las tablas).

## 3. Abrir la aplicación completa (escritorio)

```bash
source venv/bin/activate
PYTHONPATH=src python -m gedenaz.main
```

Al iniciar, elige **Inventario local** o **Datos en la nube**. La primera apertura crea el archivo SQLite local. En Datos en la nube puedes consultar tablas de TiDB o copiar todos los datos en cualquiera de las dos direcciones; la base de destino se reemplaza, después de confirmar la operación.

## 4. App móvil (opcional)

La app Kivy se conecta directamente a la base TiDB configurada para el escritorio, con TLS. No necesita iniciar `scripts/run_api.py`.

Para ejecutarla en el computador:
```bash
pip install -r mobile/requirements-desktop.txt
sudo apt install -y libgl1 libmtdev1 libsdl2-2.0-0
python mobile/main.py
```

El cliente móvil reutiliza la configuración del entorno de desarrollo cuando se ejecuta desde el repositorio. Para el APK, define el usuario y contraseña en `mobile/build_defaults.py` antes de compilar; el usuario final no verá controles de configuración. El menú móvil ofrece una opción local en el dispositivo y otra compartida, con inventario, ventas, pagos, calendario, estadísticas y sincronización.

## 5. Pruebas automáticas
```bash
pytest
```

## Problemas frecuentes

| Síntoma | Solución |
|---|---|
| `Unknown database 'gedenaz_final'` | Ejecuta `python scripts/apply_schema.py` (la crea). |
| `Unknown column ...` | `DB_NAME` debe ser `gedenaz_final`, no `gedenaz`. |
| `Invalid CA Certificate` | Debe existir `secrets/tidb-ca.pem`. |
| `No module named tkinter` | `sudo apt install -y python3-tk`. |
| No abre ninguna ventana | Falta WSLg: `wsl --update` en PowerShell de Windows y `wsl --shutdown`. |
| `.env` con la clave: no lo subas a GitHub | Ya está en `.gitignore`. |
