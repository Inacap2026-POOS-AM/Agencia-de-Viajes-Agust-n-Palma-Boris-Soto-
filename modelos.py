from abc import ABC, abstractmethod
from datetime import date

import bcrypt


class Usuario(ABC):
    def __init__(self, nombre, email, password_hash, id=None):
        self.id = id
        self.nombre = nombre
        self.email = email
        self._password_hash = password_hash

    @staticmethod
    def generar_hash(password):
        datos = password.encode("utf-8")
        if len(password) < 8 or len(datos) > 72:
            raise ValueError("La contraseña debe tener entre 8 caracteres y 72 bytes")
        return bcrypt.hashpw(datos, bcrypt.gensalt())

    def verificar_password(self, password):
        datos = password.encode("utf-8")
        return len(datos) <= 72 and bcrypt.checkpw(datos, self._password_hash)

    @abstractmethod
    def obtener_permisos(self):
        """Cada tipo de usuario define sus permisos."""


class Cliente(Usuario):
    def obtener_permisos(self):
        return {"ver_paquetes", "reservar", "ver_historial"}


class Administrador(Usuario):
    def obtener_permisos(self):
        return {"ver_paquetes", "gestionar_destinos", "gestionar_paquetes"}


class Destino:
    def __init__(self, nombre, pais, descripcion, costo, id=None):
        self.id = id
        self.actualizar(nombre, pais, descripcion, costo)

    def actualizar(self, nombre, pais, descripcion, costo):
        if costo < 0:
            raise ValueError("El costo no puede ser negativo")
        self.nombre = nombre
        self.pais = pais
        self.descripcion = descripcion
        self.costo = costo


class PaqueteTuristico:
    def __init__(self, nombre, fecha_inicio, fecha_fin, cupos, margen,
                 destinos, cupos_ocupados=0, id=None):
        if len(destinos) < 2:
            raise ValueError("Un paquete necesita al menos dos destinos")
        if fecha_fin < fecha_inicio:
            raise ValueError("La fecha de fin no puede ser anterior a la de inicio")
        if cupos < 1:
            raise ValueError("El paquete debe tener al menos un cupo")
        if margen < 0:
            raise ValueError("El margen no puede ser negativo")
        self.id = id
        self.nombre = nombre
        self.fecha_inicio = fecha_inicio
        self.fecha_fin = fecha_fin
        self.cupos = cupos
        self.margen = margen
        self.destinos = destinos
        self.cupos_ocupados = cupos_ocupados

    @property
    def cupos_libres(self):
        return self.cupos - self.cupos_ocupados

    def calcular_costo(self):
        suma = sum(destino.costo for destino in self.destinos)
        return round(suma * (1 + self.margen))

    def hay_disponibilidad(self, personas=1):
        return self.fecha_inicio > date.today() and self.cupos_libres >= personas


class Reserva:
    def __init__(self, cliente_id, paquete_id, personas, total,
                 estado="confirmada", fecha=None, id=None):
        if personas < 1:
            raise ValueError("La cantidad de personas debe ser al menos 1")
        self.id = id
        self.cliente_id = cliente_id
        self.paquete_id = paquete_id
        self.personas = personas
        self.total = total
        self.estado = estado
        self.fecha = fecha or date.today()

    def cancelar(self):
        if self.estado == "cancelada":
            raise ValueError("La reserva ya está cancelada")
        self.estado = "cancelada"


if __name__ == "__main__":
    clave = Usuario.generar_hash("clave-de-prueba")
    for usuario in (Cliente("Ana", "ana@correo.cl", clave),
                    Administrador("Luis", "luis@correo.cl", clave)):
        print(type(usuario).__name__, sorted(usuario.obtener_permisos()))
    print("Contraseña correcta:", usuario.verificar_password("clave-de-prueba"))
    print("Contraseña errónea:", usuario.verificar_password("otra-clave"))

    destinos = [Destino("Cusco", "Perú", "Ciudad histórica", 300000),
                Destino("Lima", "Perú", "Capital", 200000)]
    paquete = PaqueteTuristico("Perú", date(2099, 1, 10), date(2099, 1, 17),
                               10, 0.15, destinos, cupos_ocupados=8)
    print("Costo por persona:", paquete.calcular_costo())
    print("¿Hay lugar para 2?", paquete.hay_disponibilidad(2))
    print("¿Hay lugar para 3?", paquete.hay_disponibilidad(3))