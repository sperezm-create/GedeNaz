# GedeNaz App

Aplicación de escritorio (Python + MySQL) y cliente Android (Kivy) para la gestión de inventario de joyas de la empresa GedeNaz. Proyecto del curso Taller de Sistemas de Información (INFB8082), Grupo N°6.

Incluye registro de ventas desde el inventario, boletas internas, descuento de stock, planes de cuotas sin interés con abonos parciales, calendario con historial por fecha y hora e indicadores de productos y tallas más vendidas por destinatario. Las estadísticas también resumen la cantidad de ventas e ingresos del mes actual. Los productos registran material y talla; cada línea de venta conserva si fue para hombre o mujer.

Al iniciar la aplicación de escritorio puedes elegir **Inventario local** o **Datos en la nube**. El inventario local usa SQLite en `data/gedenaz_local.sqlite3`, sin depender de un servidor local; la opción nube permite consultar TiDB y reemplazar los datos completos en cualquiera de los dos sentidos.

## Memoria y bitácora

- [`docs/MEMORIA_PROYECTO.md`](docs/MEMORIA_PROYECTO.md) — foto del estado actual del proyecto (léelo primero si vuelves después de un tiempo).
- [`docs/BITACORA.md`](docs/BITACORA.md) — registro cronológico de qué se hizo en cada sesión de trabajo.
- [`docs/planificacion/requerimientos-y-horas-hombre.md`](docs/planificacion/requerimientos-y-horas-hombre.md) — requerimientos consolidados y estimación de esfuerzo para los cuatro integrantes.

## Especificaciones (spec-first)

Este proyecto se desarrolla en modalidad **spec-first**: antes de programar un cambio de alcance, requisito o modelo de datos, se actualiza el documento correspondiente en [`docs/specs/`](docs/specs/):

1. [00-vision-y-alcance.md](docs/specs/00-vision-y-alcance.md) — resumen, problema, objetivos, alcance.
2. [01-requisitos-funcionales.md](docs/specs/01-requisitos-funcionales.md) — RF1–RF7 con criterios de aceptación.
3. [02-modelo-de-datos.md](docs/specs/02-modelo-de-datos.md) — productos, ventas y esquema MySQL.
4. [03-arquitectura.md](docs/specs/03-arquitectura.md) — arquitectura de 3 capas y stack tecnológico.
5. [04-plan-de-trabajo.md](docs/specs/04-plan-de-trabajo.md) — fases, hitos y roles (Carta Gantt).
6. [05-entorno-desarrollo.md](docs/specs/05-entorno-desarrollo.md) — cómo levantar el entorno de desarrollo.

## Quickstart

```bash
python -m venv venv
# Windows: .\venv\Scripts\Activate.ps1   |   macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # configurar la conexión TiDB DB_*
pytest
# Windows PowerShell, desde la raíz del proyecto:
$env:PYTHONPATH = "src"; python -m gedenaz.main
```

Detalle completo en [05-entorno-desarrollo.md](docs/specs/05-entorno-desarrollo.md).

## Cliente Android

La app de escritorio permanece en `src/gedenaz/ui/`. El cliente Kivy de Android está en `mobile/` y se conecta directamente a TiDB por MySQL/TLS, sin pasar por la API.

1. El APK incluye el host `gateway01.us-east-1.prod.aws.tidbcloud.com`, puerto `4000`, la base `gedenaz_final` y el certificado CA de TiDB.
2. Las credenciales de acceso deben configurarse en `mobile/build_defaults.py` antes de compilar el APK. La app no muestra controles de configuración al usuario y no necesita ejecutar la API.
3. Para generar un APK, usa Linux o WSL2, instala Buildozer y, desde `mobile/`, ejecuta `buildozer android debug`.
4. El menú móvil ofrece inventario SQLite local en el dispositivo y datos en TiDB, con productos, ventas, cuotas, abonos, calendario, estadísticas y sincronización.

El cliente móvil se conecta directamente a TiDB usando MySQL/TLS; no requiere ejecutar la API. El inventario local del móvil se guarda en SQLite dentro del dispositivo y es independiente del archivo local del escritorio. Para conectarse sin completar la configuración en cada teléfono, el APK debe compilarse con credenciales TiDB; esas credenciales pueden extraerse del APK, por lo que se recomienda usar un usuario de base de datos con permisos mínimos. Consulta [docs/specs/05-entorno-desarrollo.md](docs/specs/05-entorno-desarrollo.md).

Para habilitar ventas en una base existente, seleccionar la base `gedenaz` en MySQL Workbench y ejecutar las sentencias `CREATE TABLE venta` y `CREATE TABLE detalle_venta` de `src/gedenaz/data/schema.sql` (sin repetir las sentencias `CREATE INDEX` del inventario). La boleta generada es un comprobante interno, no un documento tributario electrónico.

Si `venta` ya estaba creada, agrega la columna que permite anular boletas conservando su historial:

```sql
USE gedenaz;
ALTER TABLE venta
  ADD COLUMN anulada TINYINT(1) NOT NULL DEFAULT 0;
```

La anulación de una boleta repone todas las unidades de sus productos, la conserva en el historial marcada como anulada y la excluye de las estadísticas. Solo puede anularse una vez.

Para habilitar el porcentaje de ventas por categoría en una base que ya tenía `detalle_venta`, ejecuta una sola vez:

```sql
USE gedenaz;
ALTER TABLE detalle_venta
  ADD COLUMN categoria_producto VARCHAR(60) NOT NULL DEFAULT '';

UPDATE detalle_venta AS dv
INNER JOIN producto AS p ON p.id = dv.producto_id
SET dv.categoria_producto = p.categoria
WHERE dv.categoria_producto = '';
```

La pestaña Estadísticas muestra participación por unidades vendidas de cada categoría y precios unitarios agrupados por unidades, ordenados del más vendido al menos vendido. Las boletas anuladas no se incluyen.

Si al guardar un producto aparece `1054 (42S22): Unknown column 'fecha_ultimo_ingreso'`, actualizar la tabla existente una sola vez desde MySQL Workbench:

```sql
USE gedenaz;
ALTER TABLE producto
  ADD COLUMN fecha_ultimo_ingreso DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP;
```

`CREATE TABLE IF NOT EXISTS` no agrega columnas a tablas que ya existían; esta actualización conserva los productos y el stock actuales.

Para instalaciones existentes, habilitar material/talla y el historial de destinatario en MySQL Workbench ejecutando una sola vez (no repetir si las columnas ya existen):

```sql
USE gedenaz;
ALTER TABLE producto
  ADD COLUMN material VARCHAR(60) NOT NULL DEFAULT 'Sin especificar',
  ADD COLUMN talla VARCHAR(30) NOT NULL DEFAULT 'Única';

ALTER TABLE detalle_venta
  ADD COLUMN material_producto VARCHAR(60) NOT NULL DEFAULT 'Sin especificar',
  ADD COLUMN talla_producto VARCHAR(30) NOT NULL DEFAULT 'Única',
  ADD COLUMN genero_destino VARCHAR(20) NOT NULL DEFAULT 'No especificado';

CREATE INDEX idx_venta_fecha ON venta (fecha);
```

La columna `venta.fecha` ya registra la fecha/hora completa, así que el calendario no requiere alterar las ventas existentes. El detalle conserva los nuevos datos para las ventas futuras; las ventas antiguas muestran los valores predeterminados porque esos datos no estaban registrados.

Para habilitar los planes de cuotas sin interés en una base existente, ejecutar una sola vez el script `src/gedenaz/data/installment_migration.sql` en MySQL Workbench. La pestaña Ventas permite seleccionar entre 2 y 120 cuotas, frecuencia y primer vencimiento; luego, desde el historial, se registran abonos parciales contra una cuota y se consulta cuánto se pagó y cuánto queda pendiente. Una venta con abonos no se puede anular desde la aplicación, ya que las devoluciones de dinero aún no se registran.

## Stack

Python 3.11+ · Tkinter · MySQL · `mysql-connector-python` · pytest · VS Code · Git/GitHub · Jira (Kanban).

## Equipo

Sebastián Pérez · Francisco Jara (jefe de proyecto) · Cristóbal Sierra Porras · Nicolas Silva.
