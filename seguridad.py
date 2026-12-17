import re
from datetime import datetime

PATRON_EMAIL = re.compile(r"[a-z0-9._%+-]+@[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,}")


class ErrorValidacion(ValueError):
    """Indica qué dato ingresado se debe corregir."""


def validar_texto(valor, campo, maximo=100):
    texto = valor.strip()
    if not texto:
        raise ErrorValidacion(f"{campo}: es obligatorio")
    if len(texto) > maximo:
        raise ErrorValidacion(f"{campo}: admite hasta {maximo} caracteres")
    return texto


def validar_email(valor):
    email = validar_texto(valor, "Correo").lower()
    if not PATRON_EMAIL.fullmatch(email):
        raise ErrorValidacion("Correo: usa un formato como nombre@correo.cl")
    return email


def validar_password(valor):
    if len(valor) < 8:
        raise ErrorValidacion("Contraseña: debe tener al menos 8 caracteres")
    if len(valor.encode("utf-8")) > 72:
        raise ErrorValidacion("Contraseña: es demasiado larga")
    if not any(c.isalpha() for c in valor) or not any(c.isdigit() for c in valor):
        raise ErrorValidacion("Contraseña: debe incluir letras y números")
    if not any(c.isupper() for c in valor):
        raise ErrorValidacion("Contraseña: debe incluir al menos una mayúscula")
    return valor


def validar_entero(valor, campo, minimo=0, maximo=100_000_000):
    try:
        numero = int(valor.strip())
    except ValueError:
        raise ErrorValidacion(f"{campo}: ingresa un número entero, sin puntos") from None
    if not minimo <= numero <= maximo:
        raise ErrorValidacion(f"{campo}: debe estar entre {minimo} y {maximo}")
    return numero


def validar_margen(valor):
    return validar_entero(valor, "Margen (%)", 0, 100) / 100


def validar_fecha(valor, campo):
    try:
        return datetime.strptime(valor.strip(), "%d-%m-%Y").date()
    except ValueError:
        raise ErrorValidacion(f"{campo}: usa una fecha real, como 25-01-2027") from None


if __name__ == "__main__":
    print("Correo:", validar_email("  Ana@Correo.CL "))
    print("Costo:", validar_entero("300000", "Costo"))
    print("Margen:", validar_margen("15"))
    print("Fecha:", validar_fecha("25-01-2027", "Fecha de inicio"))

    print("--- Datos que se deben rechazar ---")
    pruebas = [
        (validar_texto, ("   ", "Nombre")),
        (validar_email, ("' OR '1'='1",)),
        (validar_password, ("corta1",)),
        (validar_password, ("sololetras",)),
        (validar_entero, ("300.000", "Costo")),
        (validar_entero, ("-5", "Costo")),
        (validar_fecha, ("31-02-2027", "Fecha de inicio")),
        (validar_password, ("sinmayuscula1",)),
    ]
    for funcion, argumentos in pruebas:
        try:
            funcion(*argumentos)
            print("ERROR: se aceptó un dato inválido")
        except ErrorValidacion as error:
            print("Rechazado ->", error)