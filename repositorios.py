import sqlite3
from abc import ABC, abstractmethod
from contextlib import contextmanager
from datetime import date

from db import TABLAS
from modelos import Administrador, Cliente, Destino, PaqueteTuristico, Reserva


@contextmanager
def transaccion(conexion):
    """Guarda todos los cambios juntos o no guarda ninguno."""
    if conexion.in_transaction:
        yield
        return
    conexion.execute("BEGIN IMMEDIATE")
    try:
        yield
        conexion.execute("COMMIT")
    except BaseException:
        conexion.execute("ROLLBACK")
        raise


class Repositorio(ABC):
    def __init__(self, conexion):
        self._conexion = conexion

    @abstractmethod
    def guardar(self, entidad):
        """Crea el registro si no tiene id; si lo tiene, lo modifica."""

    @abstractmethod
    def buscar(self, id):
        """Devuelve el objeto o None si no existe."""

    @abstractmethod
    def listar(self):
        """Devuelve todos los objetos."""

    @abstractmethod
    def eliminar(self, id):
        """Elimina el registro."""


class RepositorioUsuario(Repositorio):
    CLASES = {"cliente": Cliente, "administrador": Administrador}

    def _crear_objeto(self, fila):
        if fila is None:
            return None
        clase = self.CLASES[fila["rol"]]
        return clase(fila["nombre"], fila["email"], fila["password_hash"], fila["id"])

    def guardar(self, usuario):
        rol = "administrador" if isinstance(usuario, Administrador) else "cliente"
        datos = (usuario.nombre, usuario.email, usuario._password_hash, rol)
        if usuario.id is None:
            cursor = self._conexion.execute(
                "INSERT INTO usuario (nombre, email, password_hash, rol) "
                "VALUES (?, ?, ?, ?)", datos)
            usuario.id = cursor.lastrowid
        else:
            self._conexion.execute(
                "UPDATE usuario SET nombre = ?, email = ?, password_hash = ?, rol = ? "
                "WHERE id = ?", (*datos, usuario.id))
        return usuario

    def buscar(self, id):
        return self._crear_objeto(self._conexion.execute(
            "SELECT * FROM usuario WHERE id = ?", (id,)).fetchone())

    def buscar_por_email(self, email):
        return self._crear_objeto(self._conexion.execute(
            "SELECT * FROM usuario WHERE email = ?", (email,)).fetchone())

    def listar(self):
        filas = self._conexion.execute("SELECT * FROM usuario ORDER BY nombre")
        return [self._crear_objeto(fila) for fila in filas]

    def eliminar(self, id):
        self._conexion.execute("DELETE FROM usuario WHERE id = ?", (id,))

    def leer_intentos(self, id):
        fila = self._conexion.execute(
            "SELECT intentos_fallidos, bloqueado_hasta FROM usuario WHERE id = ?",
            (id,)).fetchone()
        return fila["intentos_fallidos"], fila["bloqueado_hasta"]

    def guardar_intentos(self, id, intentos, bloqueado_hasta=None):
        self._conexion.execute(
            "UPDATE usuario SET intentos_fallidos = ?, bloqueado_hasta = ? WHERE id = ?",
            (intentos, bloqueado_hasta, id))


class RepositorioDestino(Repositorio):
    def _crear_objeto(self, fila):
        return Destino(fila["nombre"], fila["pais"], fila["descripcion"],
                       fila["costo"], fila["id"])

    def guardar(self, destino):
        datos = (destino.nombre, destino.pais, destino.descripcion, destino.costo)
        if destino.id is None:
            cursor = self._conexion.execute(
                "INSERT INTO destino (nombre, pais, descripcion, costo) "
                "VALUES (?, ?, ?, ?)", datos)
            destino.id = cursor.lastrowid
        else:
            self._conexion.execute(
                "UPDATE destino SET nombre = ?, pais = ?, descripcion = ?, costo = ? "
                "WHERE id = ?", (*datos, destino.id))
        return destino

    def buscar(self, id):
        fila = self._conexion.execute(
            "SELECT * FROM destino WHERE id = ?", (id,)).fetchone()
        return self._crear_objeto(fila) if fila else None

    def listar(self):
        filas = self._conexion.execute("SELECT * FROM destino ORDER BY nombre")
        return [self._crear_objeto(fila) for fila in filas]

    def listar_por_paquete(self, paquete_id):
        filas = self._conexion.execute(
            "SELECT d.* FROM destino d "
            "JOIN paquete_destino pd ON pd.destino_id = d.id "
            "WHERE pd.paquete_id = ? ORDER BY d.nombre", (paquete_id,))
        return [self._crear_objeto(fila) for fila in filas]

    def eliminar(self, id):
        try:
            self._conexion.execute("DELETE FROM destino WHERE id = ?", (id,))
        except sqlite3.IntegrityError:
            raise ValueError("No se puede eliminar: el destino está en un paquete") from None


class RepositorioPaquete(Repositorio):
    CONSULTA = """
        SELECT p.*, COALESCE(SUM(r.personas), 0) AS ocupados
        FROM paquete p
        LEFT JOIN reserva r ON r.paquete_id = p.id AND r.estado = 'confirmada'
    """

    def _crear_objeto(self, fila):
        destinos = RepositorioDestino(self._conexion).listar_por_paquete(fila["id"])
        return PaqueteTuristico(
            fila["nombre"], date.fromisoformat(fila["fecha_inicio"]),
            date.fromisoformat(fila["fecha_fin"]), fila["cupos"], fila["margen"],
            destinos, fila["ocupados"], fila["id"])

    def guardar(self, paquete):
        datos = (paquete.nombre, paquete.fecha_inicio.isoformat(),
                 paquete.fecha_fin.isoformat(), paquete.cupos, paquete.margen)
        with transaccion(self._conexion):
            if paquete.id is None:
                cursor = self._conexion.execute(
                    "INSERT INTO paquete (nombre, fecha_inicio, fecha_fin, cupos, margen) "
                    "VALUES (?, ?, ?, ?, ?)", datos)
                paquete_id = cursor.lastrowid
            else:
                paquete_id = paquete.id
                self._conexion.execute(
                    "UPDATE paquete SET nombre = ?, fecha_inicio = ?, fecha_fin = ?, "
                    "cupos = ?, margen = ? WHERE id = ?", (*datos, paquete_id))
                self._conexion.execute(
                    "DELETE FROM paquete_destino WHERE paquete_id = ?", (paquete_id,))
            self._conexion.executemany(
                "INSERT INTO paquete_destino (paquete_id, destino_id) VALUES (?, ?)",
                [(paquete_id, destino.id) for destino in paquete.destinos])
        paquete.id = paquete_id
        return paquete

    def buscar(self, id):
        fila = self._conexion.execute(
            self.CONSULTA + " WHERE p.id = ? GROUP BY p.id", (id,)).fetchone()
        return self._crear_objeto(fila) if fila else None

    def listar(self):
        filas = self._conexion.execute(
            self.CONSULTA + " GROUP BY p.id ORDER BY p.fecha_inicio").fetchall()
        return [self._crear_objeto(fila) for fila in filas]

    def eliminar(self, id):
        try:
            self._conexion.execute("DELETE FROM paquete WHERE id = ?", (id,))
        except sqlite3.IntegrityError:
            raise ValueError("No se puede eliminar: el paquete tiene reservas") from None


class RepositorioReserva(Repositorio):
    def _crear_objeto(self, fila):
        return Reserva(fila["cliente_id"], fila["paquete_id"], fila["personas"],
                       fila["total"], fila["estado"],
                       date.fromisoformat(fila["fecha"]), fila["id"])

    def guardar(self, reserva):
        datos = (reserva.cliente_id, reserva.paquete_id, reserva.personas,
                 reserva.total, reserva.estado, reserva.fecha.isoformat())
        if reserva.id is None:
            cursor = self._conexion.execute(
                "INSERT INTO reserva "
                "(cliente_id, paquete_id, personas, total, estado, fecha) "
                "VALUES (?, ?, ?, ?, ?, ?)", datos)
            reserva.id = cursor.lastrowid
        else:
            self._conexion.execute(
                "UPDATE reserva SET cliente_id = ?, paquete_id = ?, personas = ?, "
                "total = ?, estado = ?, fecha = ? WHERE id = ?", (*datos, reserva.id))
        return reserva

    def buscar(self, id):
        fila = self._conexion.execute(
            "SELECT * FROM reserva WHERE id = ?", (id,)).fetchone()
        return self._crear_objeto(fila) if fila else None

    def listar(self):
        filas = self._conexion.execute("SELECT * FROM reserva ORDER BY id")
        return [self._crear_objeto(fila) for fila in filas]

    def listar_por_cliente(self, cliente_id):
        filas = self._conexion.execute(
            "SELECT * FROM reserva WHERE cliente_id = ? ORDER BY id DESC", (cliente_id,))
        return [self._crear_objeto(fila) for fila in filas]

    def eliminar(self, id):
        self._conexion.execute("DELETE FROM reserva WHERE id = ?", (id,))


if __name__ == "__main__":
    # La prueba usa una base temporal en memoria: no toca tu archivo .db
    conexion = sqlite3.connect(":memory:", isolation_level=None)
    conexion.row_factory = sqlite3.Row
    conexion.execute("PRAGMA foreign_keys = ON")
    conexion.executescript(TABLAS)

    usuarios = RepositorioUsuario(conexion)
    destinos = RepositorioDestino(conexion)
    paquetes = RepositorioPaquete(conexion)
    reservas = RepositorioReserva(conexion)

    ana = usuarios.guardar(Cliente("Ana", "ana@correo.cl", Cliente.generar_hash("clave-123")))
    print("Usuario:", type(usuarios.buscar_por_email("ana@correo.cl")).__name__)
    print("Inyección SQL:", usuarios.buscar_por_email("' OR '1'='1"))

    cusco = destinos.guardar(Destino("Cusco", "Perú", "Ciudad histórica", 300000))
    lima = destinos.guardar(Destino("Lima", "Perú", "Capital", 200000))
    lima.actualizar("Lima", "Perú", "Capital", 250000)
    destinos.guardar(lima)
    print("Destinos:", [(d.nombre, d.costo) for d in destinos.listar()])

    peru = paquetes.guardar(PaqueteTuristico(
        "Perú", date(2099, 1, 10), date(2099, 1, 17), 10, 0.10, [cusco, lima]))
    reserva = reservas.guardar(Reserva(ana.id, peru.id, 2, peru.calcular_costo() * 2))
    print("Total de la reserva:", reserva.total)
    print("Cupos libres:", paquetes.buscar(peru.id).cupos_libres)

    for repositorio, id in ((destinos, cusco.id), (paquetes, peru.id)):
        try:
            repositorio.eliminar(id)
            print("ERROR: se eliminó un registro en uso")
        except ValueError as error:
            print("Protegido ->", error)

    reserva.cancelar()
    reservas.guardar(reserva)
    print("Cupos tras cancelar:", paquetes.buscar(peru.id).cupos_libres)
    conexion.close()