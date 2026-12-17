import sqlite3
from datetime import date, datetime, timedelta

from db import TABLAS
from modelos import (Administrador, Cliente, Destino, PaqueteTuristico, Reserva,
                     Usuario)
from repositorios import (RepositorioDestino, RepositorioPaquete, RepositorioReserva,
                          RepositorioUsuario, transaccion)
from seguridad import validar_email, validar_password, validar_texto

MAX_INTENTOS = 5
MINUTOS_BLOQUEO = 15


class ErrorPermiso(Exception):
    """El usuario no puede realizar la operación."""


class ServicioAutenticacion:
    def __init__(self, conexion, reloj=datetime.now):
        self._conexion = conexion
        self._repositorio = RepositorioUsuario(conexion)
        self._reloj = reloj
        self._hash_falso = Usuario.generar_hash("clave-sin-uso-1")
        self.usuario_actual = None

    def _guardar_nuevo(self, clase, nombre, email, password):
        nombre = validar_texto(nombre, "Nombre")
        email = validar_email(email)
        password_hash = Usuario.generar_hash(validar_password(password))
        try:
            return self._repositorio.guardar(clase(nombre, email, password_hash))
        except sqlite3.IntegrityError:
            raise ValueError("Ese correo ya está registrado") from None

    def registrar(self, nombre, email, password):
        return self._guardar_nuevo(Cliente, nombre, email, password)

    def existe_administrador(self):
        return any(isinstance(u, Administrador) for u in self._repositorio.listar())

    def crear_primer_administrador(self, nombre, email, password):
        with transaccion(self._conexion):
            if self.existe_administrador():
                raise ErrorPermiso("Ya existe un administrador")
            return self._guardar_nuevo(Administrador, nombre, email, password)

    def iniciar_sesion(self, email, password):
        mensaje = "Correo o contraseña incorrectos"
        usuario = self._repositorio.buscar_por_email(email.strip().lower())
        if usuario is None:
            # Se hace el mismo trabajo para no revelar si el correo existe
            Cliente("", "", self._hash_falso).verificar_password(password)
            raise ErrorPermiso(mensaje)

        intentos, bloqueado_hasta = self._repositorio.leer_intentos(usuario.id)
        ahora = self._reloj()
        if bloqueado_hasta and ahora < datetime.fromisoformat(bloqueado_hasta):
            raise ErrorPermiso("Cuenta bloqueada temporalmente. Intenta más tarde")

        if not usuario.verificar_password(password):
            intentos += 1
            if intentos >= MAX_INTENTOS:
                hasta = ahora + timedelta(minutes=MINUTOS_BLOQUEO)
                self._repositorio.guardar_intentos(usuario.id, 0, hasta.isoformat())
            else:
                self._repositorio.guardar_intentos(usuario.id, intentos)
            raise ErrorPermiso(mensaje)

        self._repositorio.guardar_intentos(usuario.id, 0)
        self.usuario_actual = usuario
        return usuario

    def cerrar_sesion(self):
        self.usuario_actual = None

    def exigir(self, permiso):
        if self.usuario_actual is None:
            raise ErrorPermiso("Debes iniciar sesión")
        if permiso not in self.usuario_actual.obtener_permisos():
            raise ErrorPermiso("No tienes permiso para esta operación")
        return self.usuario_actual


class ServicioDestinos:
    def __init__(self, conexion, autenticacion):
        self._repositorio = RepositorioDestino(conexion)
        self._autenticacion = autenticacion

    def buscar(self, id):
        self._autenticacion.exigir("ver_paquetes")
        destino = self._repositorio.buscar(id)
        if destino is None:
            raise ValueError("El destino no existe")
        return destino

    def listar(self):
        self._autenticacion.exigir("ver_paquetes")
        return self._repositorio.listar()

    def crear(self, nombre, pais, descripcion, costo):
        self._autenticacion.exigir("gestionar_destinos")
        return self._repositorio.guardar(Destino(nombre, pais, descripcion, costo))

    def modificar(self, id, nombre, pais, descripcion, costo):
        self._autenticacion.exigir("gestionar_destinos")
        destino = self.buscar(id)
        destino.actualizar(nombre, pais, descripcion, costo)
        return self._repositorio.guardar(destino)

    def eliminar(self, id):
        self._autenticacion.exigir("gestionar_destinos")
        self.buscar(id)
        self._repositorio.eliminar(id)


class ServicioPaquetes:
    def __init__(self, conexion, autenticacion):
        self._conexion = conexion
        self._repositorio = RepositorioPaquete(conexion)
        self._destinos = RepositorioDestino(conexion)
        self._autenticacion = autenticacion

    def _armar(self, nombre, inicio, fin, cupos, margen, ids_destinos,
               ocupados=0, id=None):
        if inicio <= date.today():
            raise ValueError("La fecha de inicio debe ser futura")
        destinos = [self._destinos.buscar(i) for i in dict.fromkeys(ids_destinos)]
        if None in destinos:
            raise ValueError("Uno de los destinos no existe")
        if cupos < ocupados:
            raise ValueError(f"Ya hay {ocupados} cupos reservados")
        return PaqueteTuristico(nombre, inicio, fin, cupos, margen, destinos,
                                ocupados, id)

    def buscar(self, id):
        self._autenticacion.exigir("ver_paquetes")
        paquete = self._repositorio.buscar(id)
        if paquete is None:
            raise ValueError("El paquete no existe")
        return paquete

    def listar(self):
        self._autenticacion.exigir("gestionar_paquetes")
        return self._repositorio.listar()

    def listar_disponibles(self):
        self._autenticacion.exigir("ver_paquetes")
        return [p for p in self._repositorio.listar() if p.hay_disponibilidad()]

    def cotizar(self, *datos):
        """Arma el paquete sin guardarlo, para revisar su costo."""
        self._autenticacion.exigir("gestionar_paquetes")
        return self._armar(*datos)

    def crear(self, *datos):
        self._autenticacion.exigir("gestionar_paquetes")
        return self._repositorio.guardar(self._armar(*datos))

    def modificar(self, id, *datos):
        self._autenticacion.exigir("gestionar_paquetes")
        with transaccion(self._conexion):
            ocupados = self.buscar(id).cupos_ocupados
            return self._repositorio.guardar(
                self._armar(*datos, ocupados=ocupados, id=id))

    def eliminar(self, id):
        self._autenticacion.exigir("gestionar_paquetes")
        self.buscar(id)
        self._repositorio.eliminar(id)


class ServicioReservas:
    def __init__(self, conexion, autenticacion):
        self._conexion = conexion
        self._repositorio = RepositorioReserva(conexion)
        self._paquetes = RepositorioPaquete(conexion)
        self._autenticacion = autenticacion

    def reservar(self, paquete_id, personas):
        cliente = self._autenticacion.exigir("reservar")
        if personas < 1:
            raise ValueError("La cantidad de personas debe ser al menos 1")
        with transaccion(self._conexion):
            paquete = self._paquetes.buscar(paquete_id)
            if paquete is None or not paquete.hay_disponibilidad(personas):
                raise ValueError("El paquete no tiene cupos disponibles")
            total = paquete.calcular_costo() * personas
            return self._repositorio.guardar(
                Reserva(cliente.id, paquete.id, personas, total))

    def historial(self):
        """Devuelve pares (reserva, nombre del paquete) del cliente conectado."""
        cliente = self._autenticacion.exigir("ver_historial")
        return [(reserva, self._paquetes.buscar(reserva.paquete_id).nombre)
                for reserva in self._repositorio.listar_por_cliente(cliente.id)]

    def cancelar(self, reserva_id):
        cliente = self._autenticacion.exigir("reservar")
        with transaccion(self._conexion):
            reserva = self._repositorio.buscar(reserva_id)
            if reserva is None or reserva.cliente_id != cliente.id:
                raise ValueError("No tienes una reserva con ese número")
            if self._paquetes.buscar(reserva.paquete_id).fecha_inicio <= date.today():
                raise ValueError("No se puede cancelar un viaje que ya comenzó")
            reserva.cancelar()
            return self._repositorio.guardar(reserva)


if __name__ == "__main__":
    # La prueba usa una base temporal en memoria: no toca tu archivo .db
    conexion = sqlite3.connect(":memory:", isolation_level=None)
    conexion.row_factory = sqlite3.Row
    conexion.execute("PRAGMA foreign_keys = ON")
    conexion.executescript(TABLAS)

    hora = [datetime(2027, 1, 1, 10, 0)]  # reloj de prueba
    auth = ServicioAutenticacion(conexion, reloj=lambda: hora[0])
    destinos = ServicioDestinos(conexion, auth)
    paquetes = ServicioPaquetes(conexion, auth)
    reservas = ServicioReservas(conexion, auth)

    def intentar(titulo, funcion, *datos):
        try:
            funcion(*datos)
            print(f"{titulo}: permitido")
        except (ErrorPermiso, ValueError) as error:
            print(f"{titulo}: {error}")

    auth.crear_primer_administrador("Luis", "luis@correo.cl", "Admin-123")
    auth.registrar("Ana", "ana@correo.cl", "Clave-123")
    auth.registrar("Beto", "beto@correo.cl", "Clave-123")
    intentar("Segundo administrador", auth.crear_primer_administrador,
             "Eva", "eva@correo.cl", "Clave-123")
    intentar("Correo repetido", auth.registrar, "Ana", "ANA@correo.cl", "Clave-123")
    intentar("Sin sesión", destinos.listar)

    auth.iniciar_sesion("luis@correo.cl", "Admin-123")
    cusco = destinos.crear("Cusco", "Perú", "Ciudad histórica", 300000)
    lima = destinos.crear("Lima", "Perú", "Capital", 200000)
    peru = paquetes.crear("Perú", date(2099, 1, 10), date(2099, 1, 17), 3, 0.10,
                          [cusco.id, lima.id])

    auth.iniciar_sesion("ana@correo.cl", "Clave-123")
    intentar("Cliente crea un destino", destinos.crear, "X", "X", "X", 1)
    reserva = reservas.reservar(peru.id, 2)
    print("Reserva de Ana:", reserva.total)

    auth.iniciar_sesion("beto@correo.cl", "Clave-123")
    intentar("Beto reserva 2 y queda 1", reservas.reservar, peru.id, 2)
    intentar("Beto cancela la de Ana", reservas.cancelar, reserva.id)
    print("Reservas que ve Beto:", len(reservas.historial()))
    auth.cerrar_sesion()

    for numero in range(1, 6):
        intentar(f"Intento fallido {numero}", auth.iniciar_sesion, "ana@correo.cl", "mala")
    intentar("Contraseña correcta", auth.iniciar_sesion, "ana@correo.cl", "Clave-123")
    hora[0] += timedelta(minutes=16)
    intentar("16 minutos después", auth.iniciar_sesion, "ana@correo.cl", "Clave-123")
    conexion.close()