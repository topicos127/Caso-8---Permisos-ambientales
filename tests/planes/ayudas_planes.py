"""Ayudas de la suite Robot de planes y cobro simulado."""


def tarjeta(numero, anio=2032, cvc="123"):
    """Cuerpo para POST /plan/tarjeta."""
    return {"numero": str(numero), "mes": 12, "anio": int(anio), "cvc": str(cvc)}
