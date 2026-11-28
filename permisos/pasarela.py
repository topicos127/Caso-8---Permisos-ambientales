"""Pasarela de pago SIMULADA (proyecto academico). Ningun cobro es real y nunca sale nada de esta aplicacion.

Se comporta como lo haria una pasarela de verdad en lo que importa para el diseño:
- el numero de la tarjeta se valida (Luhn, vencimiento, CVC) y se descarta: solo se guarda la marca,
  los ultimos 4 digitos y un identificador opaco (token). El numero completo y el CVC NO se guardan nunca;
- cobrar se hace con el token, y puede salir aprobado o rechazado segun la tarjeta de prueba.

Tarjetas de prueba (las mismas ideas que usan las pasarelas reales en modo de pruebas):
    4242 4242 4242 4242   Visa, siempre aprobada
    5555 5555 5555 4444   Mastercard, siempre aprobada
    4000 0000 0000 0002   rechazada
    4000 0000 0000 9995   fondos insuficientes
"""
import re
import secrets
from datetime import date

PRUEBA_APROBADAS = {"4242424242424242": "visa", "5555555555554444": "mastercard"}
PRUEBA_RECHAZOS = {
    "4000000000000002": ("tarjeta_rechazada", "El banco rechazó la tarjeta."),
    "4000000000009995": ("fondos_insuficientes", "La tarjeta no tiene fondos suficientes."),
}
TARJETAS_DE_PRUEBA = [
    {"numero": "4242 4242 4242 4242", "resultado": "Aprobada (Visa)"},
    {"numero": "5555 5555 5555 4444", "resultado": "Aprobada (Mastercard)"},
    {"numero": "4000 0000 0000 0002", "resultado": "Rechazada"},
    {"numero": "4000 0000 0000 9995", "resultado": "Fondos insuficientes"},
]


class TarjetaInvalida(ValueError):
    """La tarjeta no pasa las validaciones basicas (se avisa que campo corregir)."""


def _luhn(numero):
    suma = 0
    for i, c in enumerate(reversed(numero)):
        d = int(c)
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        suma += d
    return suma % 10 == 0


def marca_de(numero):
    if numero in PRUEBA_APROBADAS:
        return PRUEBA_APROBADAS[numero]
    if numero.startswith("4"):
        return "visa"
    if re.match(r"^(5[1-5]|2[2-7])", numero):
        return "mastercard"
    if re.match(r"^3[47]", numero):
        return "amex"
    return "tarjeta"


def validar_tarjeta(numero, mes, anio, cvc, hoy=None):
    """Devuelve (numero_limpio, mes, anio) o lanza TarjetaInvalida. No toca el cvc mas alla de revisarlo."""
    hoy = hoy or date.today()
    limpio = re.sub(r"[ -]", "", str(numero or ""))
    if not limpio.isdigit() or not 13 <= len(limpio) <= 19 or not _luhn(limpio):
        raise TarjetaInvalida("El número de la tarjeta no es válido.")
    try:
        mes, anio = int(mes), int(anio)
    except (TypeError, ValueError):
        raise TarjetaInvalida("Indique el mes y el año de vencimiento.")
    if anio < 100:
        anio += 2000
    if not 1 <= mes <= 12:
        raise TarjetaInvalida("El mes de vencimiento no es válido.")
    if (anio, mes) < (hoy.year, hoy.month):
        raise TarjetaInvalida("La tarjeta está vencida.")
    if anio > hoy.year + 20:
        raise TarjetaInvalida("El año de vencimiento no es válido.")
    cvc = str(cvc or "")
    if not re.fullmatch(r"\d{3,4}", cvc):
        raise TarjetaInvalida("El código de seguridad (CVC) debe tener 3 o 4 dígitos.")
    return limpio, mes, anio


def registrar_tarjeta(numero, mes, anio, cvc, hoy=None):
    """Valida y 'tokeniza' la tarjeta. El resultado es lo UNICO que se guarda en la base."""
    limpio, mes, anio = validar_tarjeta(numero, mes, anio, cvc, hoy)
    destino = PRUEBA_RECHAZOS.get(limpio)
    # El token lleva dentro como debe comportarse el cobro de prueba (en una pasarela real eso vive del lado
    # del banco). Nunca contiene el numero.
    marca = "rechazo_" + destino[0] if destino else "ok"
    return {"token": f"tok_{marca}_{secrets.token_hex(8)}", "marca": marca_de(limpio), "ultimos4": limpio[-4:],
            "mes": mes, "anio": anio}


def cobrar(token, centavos):
    """Intenta el cobro simulado. Devuelve {'aprobado': bool, 'referencia': str, 'codigo': str, 'mensaje': str}."""
    referencia = "sim_" + secrets.token_hex(8)
    if centavos <= 0:
        return {"aprobado": True, "referencia": referencia, "codigo": "sin_cobro", "mensaje": "Nada que cobrar."}
    m = re.match(r"^tok_rechazo_([a-z_]+)_[0-9a-f]+$", token or "")
    if m:
        for codigo, mensaje in PRUEBA_RECHAZOS.values():
            if codigo == m.group(1):
                return {"aprobado": False, "referencia": referencia, "codigo": codigo, "mensaje": mensaje}
        return {"aprobado": False, "referencia": referencia, "codigo": "tarjeta_rechazada",
                "mensaje": "El banco rechazó la tarjeta."}
    if not (token or "").startswith("tok_ok_"):
        return {"aprobado": False, "referencia": referencia, "codigo": "sin_tarjeta",
                "mensaje": "No hay una tarjeta registrada."}
    return {"aprobado": True, "referencia": referencia, "codigo": "aprobado", "mensaje": "Pago aprobado."}
