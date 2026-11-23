# 03 · Arquitectura y Stack Tecnológico — GedeNaz App

> Basado en la sección 8.3 del informe y en la diapositiva "Metodología y Pila Tecnológica" de la presentación (arquitectura de 3 capas). Decisión de librería GUI (Tkinter estándar) tomada en sesión de trabajo del 2026-09-09.

## Arquitectura

El escritorio y el cliente Android usan las mismas reglas de negocio y se conectan directamente a TiDB mediante MySQL/TLS. Cada cliente conserva su propia base SQLite local; Android no requiere la API para consultar la nube.

```
┌─────────────────────────┐
│   Capa de Usuario        │  Gedalias y Nazareth (administradores) — único tipo de usuario
└────────────┬─────────────┘
             │
┌────────────▼─────────────┐
│ Capa de Presentación y    │  Python + Tkinter (src/gedenaz/ui)
│ Lógica                    │  Python — reglas de negocio, validaciones (src/gedenaz/logic)
└────────────┬─────────────┘
             │  mysql-connector-python
┌────────────▼─────────────┐
│   Capa de Datos           │  MySQL Server (src/gedenaz/data)
└───────────────────────────┘
```

## Stack tecnológico

| Elemento | Elección | Motivo |
|---|---|---|
| Lenguaje | Python (última versión estable) | Definido en informe |
| Interfaz gráfica | **Tkinter** (`tkinter` + `tkinter.ttk`, librería estándar) | Cero dependencias externas, cero costo, currícula del curso; decisión de equipo 2026-09-09 |
| Interfaz Android | **Kivy** | Cliente móvil empaquetable como APK mediante Buildozer |
| API | FastAPI + Uvicorn (opcional) | Interfaz HTTP auxiliar; no participa en el cliente Android actual |
| Base de datos | MySQL Server | Definido en informe |
| Administración BD | MySQL Workbench | Definido en informe |
| Conector Python↔MySQL | `mysql-connector-python` (conector oficial) | "Conector estándar de Python para MySQL" (informe 8.3) |
| IDE | Visual Studio Code | Definido en informe |
| Control de versiones | Git / GitHub | Definido en informe |
| Gestión de tareas | Jira (tablero Kanban: Por hacer / En curso / Terminado) | Definido en informe |
| Pruebas | `pytest` | Estándar de facto en Python, sin costo |
| Config / secretos | Variables de entorno vía `.env` (no versionado) | Evita credenciales de MySQL en el repo |

El cliente Android necesita credenciales MySQL para conectarse directamente a TiDB. Las credenciales configuradas dentro del APK pueden extraerse; usa una cuenta con permisos limitados. La API sigue disponible como componente opcional, pero el cliente Android no la utiliza.

Presupuesto de herramientas: **$0** (todo open source o de licencia gratuita).

## Estructura del repositorio

```
Proyecto/
├── docs/
│   └── specs/                  # Especificaciones (spec-first) — este directorio
├── src/
│   └── gedenaz/
│       ├── __init__.py
│       ├── main.py             # Punto de entrada de la app de escritorio
│       ├── api.py              # API para clientes remotos
│       ├── config.py           # Carga de configuración/.env
│       ├── ui/                 # Pantallas Tkinter (crear, listar, actualizar, eliminar)
│       ├── logic/              # Reglas de negocio y validaciones (independiente de la UI)
│       └── data/               # Acceso a datos MySQL (repositorio de Producto) + schema.sql
├── mobile/                     # Cliente Kivy y configuración Buildozer
├── tests/                      # Pruebas con pytest
├── .env.example                # Plantilla de variables de entorno (sin credenciales reales)
├── .gitignore
├── requirements.txt
├── README.md
└── venv/                       # Entorno virtual local (no versionado)
```

## Principio de separación de capas

- `ui/` **no** contiene lógica de negocio ni SQL: solo arma la interfaz y llama a `logic/`.
- `logic/` contiene las validaciones de [01-requisitos-funcionales.md](01-requisitos-funcionales.md) (campos obligatorios, tipos de dato, stock no negativo, etc.) y orquesta llamadas a `data/`. No importa nada de `tkinter`.
- `data/` administra el acceso MySQL de escritorio y los repositorios que reflejan el esquema de [02-modelo-de-datos.md](02-modelo-de-datos.md). `mobile/database_client.py` reutiliza dichos servicios para conectar directamente con TiDB o SQLite local.
- `api.py` valida solicitudes HTTP y orquesta servicios para usos auxiliares; el cliente Kivy no depende de ella.

Esta separación permite, si más adelante se requiere, cambiar la librería de UI sin tocar la lógica de negocio ni el acceso a datos.
# Selección de persistencia

La aplicación de escritorio y Android usan la misma API para elegir el archivo SQLite local o TiDB. Para que Android vea las mismas bases, la API debe correr en el computador que aloja el SQLite local. Ambas interfaces ofrecen inventario, ventas, pagos, calendario, estadísticas y copia completa entre los dos destinos. El acceso de aplicación no requiere login.
