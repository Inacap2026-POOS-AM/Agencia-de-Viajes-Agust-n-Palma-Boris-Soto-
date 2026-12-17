from contextlib import closing
from getpass import getpass

from db import abrir_conexion, crear_tablas
from modelos import Administrador
from seguridad import (ErrorValidacion, validar_email, validar_entero, validar_fecha,
                       validar_margen, validar_password, validar_texto)
from servicios import (ErrorPermiso, ServicioAutenticacion, ServicioDestinos,
                       ServicioPaquetes, ServicioReservas)


class Cancelado(Exception):
    """El usuario escribió 'cancelar' en un formulario."""


def pesos(monto):
    return f"${monto:,}".replace(",", ".")


def pedir(mensaje, validar, actual=None):
    """Repite la pregunta hasta recibir un dato válido."""
    sufijo = f" [{actual}]" if actual is not None else ""
    while True:
        texto = input(f"{mensaje}{sufijo}: ").strip()
        if texto.lower() == "cancelar":
            raise Cancelado
        if not texto and actual is not None:
            texto = str(actual)
        try:
            return validar(texto)
        except ErrorValidacion as error:
            print("  !", error)


def pedir_id(mensaje):
    return pedir(mensaje, lambda t: validar_entero(t, "Número", 1))


def pedir_ids(texto):
    ids = [validar_entero(parte, "Destinos", 1) for parte in texto.split(",")]
    if len(set(ids)) < 2:
        raise ErrorValidacion("Destinos: elige al menos dos distintos")
    return ids


def confirmar(pregunta):
    return input(f"{pregunta} (s/n): ").strip().lower() == "s"


def pedir_password_nueva():
    while True:
        try:
            password = validar_password(getpass("Contraseña (no se ve al escribir): "))
        except ErrorValidacion as error:
            print("  !", error)
            continue
        if password == getpass("Repite la contraseña: "):
            return password
        print("  ! Las contraseñas no coinciden")


class Aplicacion:
    def __init__(self, conexion):
        self.auth = ServicioAutenticacion(conexion)
        self.destinos = ServicioDestinos(conexion, self.auth)
        self.paquetes = ServicioPaquetes(conexion, self.auth)
        self.reservas = ServicioReservas(conexion, self.auth)

    def menu(self, titulo, opciones, salida):
        while True:
            print(f"\n=== {titulo} ===")
            for numero, (texto, _) in enumerate(opciones, 1):
                print(f"{numero}. {texto}")
            print(f"0. {salida}")
            eleccion = input("Opción: ").strip()
            if eleccion == "0":
                return
            if eleccion not in [str(n) for n in range(1, len(opciones) + 1)]:
                print("  ! Opción no válida")
                continue
            self.ejecutar(opciones[int(eleccion) - 1][1])

    def ejecutar(self, accion):
        try:
            accion()
        except Cancelado:
            print("Operación cancelada")
        except (ValueError, ErrorPermiso) as error:
            print("  !", error)
        except Exception:
            # No se muestran detalles internos al usuario
            print("  ! Ocurrió un error inesperado. Intenta de nuevo")

    # ----- Acceso -----
    def iniciar(self):
        print("\nVIAJES AVENTURA")
        while not self.auth.existe_administrador():
            print("\nPrimera ejecución: crea la cuenta del administrador")
            self.ejecutar(self.crear_administrador)
        self.menu("Inicio", [("Iniciar sesión", self.iniciar_sesion),
                             ("Registrarse", self.registrarse)], "Salir")
        print("¡Hasta pronto!")

    def pedir_cuenta(self):
        nombre = pedir("Nombre", lambda t: validar_texto(t, "Nombre"))
        email = pedir("Correo", validar_email)
        return nombre, email, pedir_password_nueva()

    def crear_administrador(self):
        self.auth.crear_primer_administrador(*self.pedir_cuenta())
        print("Administrador creado")

    def registrarse(self):
        self.auth.registrar(*self.pedir_cuenta())
        print("Cuenta creada. Ya puedes iniciar sesión")

    def iniciar_sesion(self):
        usuario = self.auth.iniciar_sesion(input("Correo: "), getpass("Contraseña: "))
        try:
            print(f"\nHola, {usuario.nombre}")
            if isinstance(usuario, Administrador):
                self.menu_administrador()
            else:
                self.menu_cliente()
        finally:
            self.auth.cerrar_sesion()

    # ----- Menús por rol -----
    def menu_administrador(self):
        self.menu("Administrador", [
            ("Listar destinos", self.listar_destinos),
            ("Registrar destino", self.crear_destino),
            ("Modificar destino", self.modificar_destino),
            ("Eliminar destino", self.eliminar_destino),
            ("Listar paquetes", self.listar_paquetes),
            ("Crear paquete", self.crear_paquete),
            ("Modificar paquete", self.modificar_paquete),
            ("Eliminar paquete", self.eliminar_paquete),
        ], "Cerrar sesión")

    def menu_cliente(self):
        self.menu("Cliente", [
            ("Ver destinos", self.listar_destinos),
            ("Ver paquetes disponibles", self.ver_disponibles),
            ("Reservar un paquete", self.reservar),
            ("Ver mi historial", self.ver_historial),
            ("Cancelar una reserva", self.cancelar_reserva),
        ], "Cerrar sesión")

    # ----- Destinos -----
    def listar_destinos(self):
        destinos = self.destinos.listar()
        if not destinos:
            print("No hay destinos registrados")
        for d in destinos:
            print(f"[{d.id}] {d.nombre}, {d.pais} - {pesos(d.costo)} - {d.descripcion}")

    def pedir_destino(self, d=None):
        return (
            pedir("Nombre", lambda t: validar_texto(t, "Nombre"), d and d.nombre),
            pedir("País", lambda t: validar_texto(t, "País"), d and d.pais),
            pedir("Descripción", lambda t: validar_texto(t, "Descripción", 300),
                  d and d.descripcion),
            pedir("Costo en pesos, sin puntos", lambda t: validar_entero(t, "Costo"),
                  d.costo if d else None),
        )

    def crear_destino(self):
        destino = self.destinos.crear(*self.pedir_destino())
        print(f"Destino registrado con el número {destino.id}")

    def modificar_destino(self):
        self.listar_destinos()
        destino = self.destinos.buscar(pedir_id("Número del destino"))
        print("Presiona Enter para mantener el valor actual")
        self.destinos.modificar(destino.id, *self.pedir_destino(destino))
        print("Destino modificado")

    def eliminar_destino(self):
        self.listar_destinos()
        destino = self.destinos.buscar(pedir_id("Número del destino"))
        if confirmar(f"¿Eliminar {destino.nombre}?"):
            self.destinos.eliminar(destino.id)
            print("Destino eliminado")

    # ----- Paquetes -----
    def mostrar_paquetes(self, paquetes):
        if not paquetes:
            print("No hay paquetes para mostrar")
        for p in paquetes:
            nombres = " + ".join(d.nombre for d in p.destinos)
            print(f"[{p.id}] {p.nombre} ({nombres})")
            print(f"    {p.fecha_inicio:%d-%m-%Y} al {p.fecha_fin:%d-%m-%Y} | "
                  f"{p.cupos_libres} de {p.cupos} cupos | "
                  f"{pesos(p.calcular_costo())} por persona")

    def listar_paquetes(self):
        self.mostrar_paquetes(self.paquetes.listar())

    def ver_disponibles(self):
        self.mostrar_paquetes(self.paquetes.listar_disponibles())

    def pedir_paquete(self, p=None):
        self.listar_destinos()
        return (
            pedir("Nombre", lambda t: validar_texto(t, "Nombre"), p and p.nombre),
            pedir("Fecha de inicio (dd-mm-aaaa)",
                  lambda t: validar_fecha(t, "Fecha de inicio"),
                  p and f"{p.fecha_inicio:%d-%m-%Y}"),
            pedir("Fecha de fin (dd-mm-aaaa)", lambda t: validar_fecha(t, "Fecha de fin"),
                  p and f"{p.fecha_fin:%d-%m-%Y}"),
            pedir("Cupos", lambda t: validar_entero(t, "Cupos", 1, 1000), p and p.cupos),
            pedir("Margen en %", validar_margen, round(p.margen * 100) if p else None),
            pedir("Números de los destinos, separados por coma", pedir_ids,
                  p and ",".join(str(d.id) for d in p.destinos)),
        )

    def crear_paquete(self):
        datos = self.pedir_paquete()
        costo = self.paquetes.cotizar(*datos).calcular_costo()
        print(f"Costo por persona: {pesos(costo)}")
        if confirmar("¿Guardar el paquete?"):
            paquete = self.paquetes.crear(*datos)
            print(f"Paquete creado con el número {paquete.id}")

    def modificar_paquete(self):
        self.listar_paquetes()
        paquete = self.paquetes.buscar(pedir_id("Número del paquete"))
        print("Presiona Enter para mantener el valor actual")
        nuevo = self.paquetes.modificar(paquete.id, *self.pedir_paquete(paquete))
        print(f"Paquete modificado. Costo por persona: {pesos(nuevo.calcular_costo())}")

    def eliminar_paquete(self):
        self.listar_paquetes()
        paquete = self.paquetes.buscar(pedir_id("Número del paquete"))
        if confirmar(f"¿Eliminar {paquete.nombre}?"):
            self.paquetes.eliminar(paquete.id)
            print("Paquete eliminado")

    # ----- Reservas -----
    def reservar(self):
        self.ver_disponibles()
        paquete = self.paquetes.buscar(pedir_id("Número del paquete"))
        personas = pedir("Cantidad de personas",
                         lambda t: validar_entero(t, "Personas", 1, 1000))
        total = paquete.calcular_costo() * personas
        if confirmar(f"¿Reservar {paquete.nombre} por {pesos(total)}?"):
            reserva = self.reservas.reservar(paquete.id, personas)
            print(f"Reserva {reserva.id} confirmada. Total: {pesos(reserva.total)}")

    def ver_historial(self):
        historial = self.reservas.historial()
        if not historial:
            print("Aún no tienes reservas")
        for r, nombre in historial:
            print(f"[{r.id}] {nombre} | {r.personas} persona(s) | {pesos(r.total)} | "
                  f"{r.estado} | {r.fecha:%d-%m-%Y}")

    def cancelar_reserva(self):
        self.ver_historial()
        reserva_id = pedir_id("Número de la reserva")
        if confirmar("¿Cancelar esta reserva?"):
            self.reservas.cancelar(reserva_id)
            print("Reserva cancelada")


def main():
    crear_tablas()
    with closing(abrir_conexion()) as conexion:
        try:
            Aplicacion(conexion).iniciar()
        except (KeyboardInterrupt, EOFError):
            print("\nPrograma cerrado")


if __name__ == "__main__":
    main()