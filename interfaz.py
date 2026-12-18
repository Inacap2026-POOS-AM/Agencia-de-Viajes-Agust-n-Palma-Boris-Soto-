import tkinter as tk
from tkinter import messagebox, ttk

from db import abrir_conexion, crear_tablas
from modelos import Administrador
from seguridad import ErrorValidacion, validar_entero
from servicios import (ErrorPermiso, ServicioAutenticacion, ServicioPaquetes,
                       ServicioReservas)


def pesos(monto):
    return f"${monto:,}".replace(",", ".")


class Aplicacion(tk.Tk):
    def __init__(self, conexion):
        super().__init__()
        self.title("Viajes Aventura")
        self.geometry("820x560")
        self.minsize(720, 500)
        self.auth = ServicioAutenticacion(conexion)
        self.paquetes = ServicioPaquetes(conexion, self.auth)
        self.reservas = ServicioReservas(conexion, self.auth)
        self.pantalla = None
        if self.auth.existe_administrador():
            self.mostrar(PantallaInicio)
        else:
            self.mostrar(PantallaRegistro, administrador=True)

    def mostrar(self, clase, **datos):
        if self.pantalla is not None:
            self.pantalla.destroy()
        self.pantalla = clase(self, **datos)
        self.pantalla.pack(fill="both", expand=True, padx=24, pady=20)

    def ejecutar(self, accion):
        """Ejecuta una acción y muestra los errores sin detalles internos."""
        try:
            return accion()
        except (ErrorValidacion, ValueError, ErrorPermiso) as error:
            messagebox.showerror("No se pudo completar", str(error), parent=self)
        except Exception:
            messagebox.showerror("Error", "Ocurrió un error inesperado. Intenta de nuevo",
                                 parent=self)

    def cerrar_sesion(self):
        self.auth.cerrar_sesion()
        self.mostrar(PantallaInicio)


class Formulario(ttk.Frame):
    """Pantalla con un título y campos de texto en columna."""

    def __init__(self, app, titulo, subtitulo=""):
        super().__init__(app)
        self.app = app
        self.campos = {}
        ttk.Label(self, text=titulo, font=("Segoe UI", 18, "bold")).pack(pady=(30, 4))
        if subtitulo:
            ttk.Label(self, text=subtitulo).pack(pady=(0, 16))
        self.cuerpo = ttk.Frame(self)
        self.cuerpo.pack()

    def agregar_campo(self, clave, etiqueta, oculto=False):
        ttk.Label(self.cuerpo, text=etiqueta).pack(anchor="w", pady=(8, 2))
        entrada = ttk.Entry(self.cuerpo, width=36, show="•" if oculto else "")
        entrada.pack()
        self.campos[clave] = entrada
        return entrada

    def valor(self, clave):
        return self.campos[clave].get()

    def agregar_boton(self, texto, accion):
        ttk.Button(self.cuerpo, text=texto, command=accion).pack(fill="x", pady=(12, 0))


class PantallaInicio(Formulario):
    def __init__(self, app):
        super().__init__(app, "Viajes Aventura", "Inicia sesión para continuar")
        self.agregar_campo("email", "Correo").focus()
        self.agregar_campo("password", "Contraseña", oculto=True).bind(
            "<Return>", lambda evento: self.iniciar_sesion())
        self.agregar_boton("Iniciar sesión", self.iniciar_sesion)
        self.agregar_boton("Crear una cuenta", lambda: app.mostrar(PantallaRegistro))

    def iniciar_sesion(self):
        usuario = self.app.ejecutar(
            lambda: self.app.auth.iniciar_sesion(self.valor("email"), self.valor("password")))
        if usuario is None:
            self.campos["password"].delete(0, "end")
        elif isinstance(usuario, Administrador):
            messagebox.showinfo("Administrador",
                                "La gestión de destinos y paquetes se hace desde la "
                                "consola:\npython main.py", parent=self.app)
            self.app.auth.cerrar_sesion()
        else:
            self.app.mostrar(PantallaCliente)


class PantallaRegistro(Formulario):
    def __init__(self, app, administrador=False):
        titulo = "Crear administrador" if administrador else "Crear una cuenta"
        aviso = ("Primera ejecución: crea la cuenta del administrador" if administrador
                 else "Mínimo 8 caracteres, con letras, números y una mayúscula")
        super().__init__(app, titulo, aviso)
        self.administrador = administrador
        self.agregar_campo("nombre", "Nombre").focus()
        self.agregar_campo("email", "Correo")
        self.agregar_campo("password", "Contraseña", oculto=True)
        self.agregar_campo("repetir", "Repite la contraseña", oculto=True)
        self.agregar_boton("Crear cuenta", self.crear)
        if not administrador:
            self.agregar_boton("Volver", lambda: app.mostrar(PantallaInicio))

    def crear(self):
        if self.valor("password") != self.valor("repetir"):
            messagebox.showerror("No se pudo completar", "Las contraseñas no coinciden",
                                 parent=self.app)
            return
        crear = (self.app.auth.crear_primer_administrador if self.administrador
                 else self.app.auth.registrar)
        datos = (self.valor("nombre"), self.valor("email"), self.valor("password"))
        if self.app.ejecutar(lambda: crear(*datos)) is not None:
            messagebox.showinfo("Listo", "Cuenta creada. Ya puedes iniciar sesión",
                                parent=self.app)
            self.app.mostrar(PantallaInicio)


class PantallaCliente(ttk.Frame):
    def __init__(self, app):
        super().__init__(app)
        self.app = app

        barra = ttk.Frame(self)
        barra.pack(fill="x")
        nombre = app.auth.usuario_actual.nombre
        ttk.Label(barra, text=f"Hola, {nombre}", font=("Segoe UI", 16, "bold")).pack(
            side="left")
        ttk.Button(barra, text="Cerrar sesión", command=app.cerrar_sesion).pack(
            side="right")

        ttk.Label(self, text="Paquetes disponibles", font=("Segoe UI", 12, "bold")).pack(
            anchor="w", pady=(18, 4))
        self.tabla_paquetes = self.crear_tabla(
            ("Paquete", "Destinos", "Fechas", "Cupos", "Por persona"),
            (150, 200, 180, 70, 110))
        acciones = ttk.Frame(self)
        acciones.pack(fill="x", pady=6)
        ttk.Label(acciones, text="Personas:").pack(side="left")
        self.personas = ttk.Spinbox(acciones, from_=1, to=1000, width=5)
        self.personas.set(1)
        self.personas.pack(side="left", padx=6)
        ttk.Button(acciones, text="Reservar el paquete seleccionado",
                   command=self.reservar).pack(side="left")

        ttk.Label(self, text="Mis reservas", font=("Segoe UI", 12, "bold")).pack(
            anchor="w", pady=(18, 4))
        self.tabla_reservas = self.crear_tabla(
            ("N°", "Paquete", "Personas", "Total", "Estado", "Fecha"),
            (50, 200, 80, 120, 100, 100))
        ttk.Button(self, text="Cancelar la reserva seleccionada",
                   command=self.cancelar).pack(anchor="w", pady=6)
        self.actualizar()

    def crear_tabla(self, columnas, anchos):
        tabla = ttk.Treeview(self, columns=columnas, show="headings", height=5,
                             selectmode="browse")
        for columna, ancho in zip(columnas, anchos):
            tabla.heading(columna, text=columna)
            tabla.column(columna, width=ancho, anchor="w")
        tabla.pack(fill="x")
        return tabla

    def actualizar(self):
        for tabla in (self.tabla_paquetes, self.tabla_reservas):
            tabla.delete(*tabla.get_children())
        for p in self.app.ejecutar(self.app.paquetes.listar_disponibles) or []:
            self.tabla_paquetes.insert("", "end", iid=str(p.id), values=(
                p.nombre, " + ".join(d.nombre for d in p.destinos),
                f"{p.fecha_inicio:%d-%m-%Y} al {p.fecha_fin:%d-%m-%Y}",
                p.cupos_libres, pesos(p.calcular_costo())))
        for r, nombre in self.app.ejecutar(self.app.reservas.historial) or []:
            self.tabla_reservas.insert("", "end", iid=str(r.id), values=(
                r.id, nombre, r.personas, pesos(r.total), r.estado,
                f"{r.fecha:%d-%m-%Y}"))

    def seleccion(self, tabla, aviso):
        elegidos = tabla.selection()
        if not elegidos:
            messagebox.showwarning("Falta elegir", aviso, parent=self.app)
            return None
        return int(elegidos[0])

    def reservar(self):
        paquete_id = self.seleccion(self.tabla_paquetes, "Selecciona un paquete de la lista")
        if paquete_id is None:
            return
        personas = self.app.ejecutar(
            lambda: validar_entero(self.personas.get(), "Personas", 1, 1000))
        if personas is None:
            return
        paquete = self.app.ejecutar(lambda: self.app.paquetes.buscar(paquete_id))
        if paquete is None:
            return
        total = pesos(paquete.calcular_costo() * personas)
        if messagebox.askyesno("Confirmar reserva",
                               f"¿Reservar {paquete.nombre} para {personas} "
                               f"persona(s) por {total}?", parent=self.app):
            reserva = self.app.ejecutar(
                lambda: self.app.reservas.reservar(paquete_id, personas))
            if reserva is not None:
                messagebox.showinfo("Reserva confirmada",
                                    f"Reserva {reserva.id} confirmada. Total: "
                                    f"{pesos(reserva.total)}", parent=self.app)
            self.actualizar()

    def cancelar(self):
        reserva_id = self.seleccion(self.tabla_reservas, "Selecciona una de tus reservas")
        if reserva_id is None:
            return
        if messagebox.askyesno("Cancelar reserva",
                               f"¿Cancelar la reserva {reserva_id}?", parent=self.app):
            if self.app.ejecutar(lambda: self.app.reservas.cancelar(reserva_id)):
                messagebox.showinfo("Listo", "Reserva cancelada", parent=self.app)
            self.actualizar()


def main():
    crear_tablas()
    conexion = abrir_conexion()
    try:
        Aplicacion(conexion).mainloop()
    finally:
        conexion.close()


if __name__ == "__main__":
    main()
