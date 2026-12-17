import sqlite3
from contextlib import closing
from pathlib import Path

RUTA_DB = Path(__file__).parent / "viajes_aventura.db"

TABLAS = """
CREATE TABLE IF NOT EXISTS usuario (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash BLOB NOT NULL,
    rol TEXT NOT NULL DEFAULT 'cliente'
        CHECK (rol IN ('cliente', 'administrador')),
    intentos_fallidos INTEGER NOT NULL DEFAULT 0,
    bloqueado_hasta TEXT
);

CREATE TABLE IF NOT EXISTS destino (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT NOT NULL,
    pais TEXT NOT NULL,
    descripcion TEXT NOT NULL,
    costo INTEGER NOT NULL CHECK (costo >= 0)
);

CREATE TABLE IF NOT EXISTS paquete (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT NOT NULL,
    fecha_inicio TEXT NOT NULL,
    fecha_fin TEXT NOT NULL,
    cupos INTEGER NOT NULL CHECK (cupos > 0),
    margen REAL NOT NULL DEFAULT 0 CHECK (margen >= 0),
    CHECK (fecha_fin >= fecha_inicio)
);

CREATE TABLE IF NOT EXISTS paquete_destino (
    paquete_id INTEGER NOT NULL REFERENCES paquete(id) ON DELETE CASCADE,
    destino_id INTEGER NOT NULL REFERENCES destino(id),
    PRIMARY KEY (paquete_id, destino_id)
);

CREATE TABLE IF NOT EXISTS reserva (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cliente_id INTEGER NOT NULL REFERENCES usuario(id),
    paquete_id INTEGER NOT NULL REFERENCES paquete(id),
    personas INTEGER NOT NULL CHECK (personas > 0),
    total INTEGER NOT NULL CHECK (total >= 0),
    estado TEXT NOT NULL DEFAULT 'confirmada'
        CHECK (estado IN ('confirmada', 'cancelada')),
    fecha TEXT NOT NULL DEFAULT CURRENT_DATE
);
"""


def abrir_conexion():
    conexion = sqlite3.connect(RUTA_DB, isolation_level=None)
    conexion.row_factory = sqlite3.Row
    conexion.execute("PRAGMA foreign_keys = ON")
    return conexion


def crear_tablas():
    with closing(abrir_conexion()) as conexion:
        conexion.executescript(TABLAS)


if __name__ == "__main__":
    crear_tablas()
    with closing(abrir_conexion()) as conexion:
        filas = conexion.execute(
            "SELECT name FROM sqlite_master "
            "WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
        print("Tablas:", [fila["name"] for fila in filas])
        print("Claves foráneas:", conexion.execute("PRAGMA foreign_keys").fetchone()[0])