"""Catalogo de planes de Apto y reglas de estado de la suscripcion.

Todo es SIMULADO (proyecto academico): ningun cobro es real. El catalogo vive en codigo y no en la base
para que la pagina publica de planes, la pantalla "Plan y facturacion" y los limites lean la misma fuente.

Dinero: siempre en centavos de dolar (enteros), nunca en decimales.
Estados de una suscripcion (columna `estado`):
    prueba      14 dias con el plan Profesional completo, sin tarjeta
    activa      pagando al dia
    gracia      el ultimo cobro fallo: 3 dias para corregir la tarjeta antes de pasar a solo lectura
    suspendida  solo lectura (los datos NUNCA se borran)
    cancelada   no se renueva; sigue vigente hasta el fin del periodo ya pagado
    cortesia    cuenta sin cobro (la define el administrador de la plataforma)
El estado EFECTIVO (`estado_efectivo`) se calcula siempre con las fechas: asi el solo lectura no depende de
que el planificador haya corrido.
"""
from datetime import timedelta

DIAS_PRUEBA = 14
DIAS_GRACIA = 3
ITBMS = 0.07  # impuesto sobre la transferencia de bienes muebles y la prestacion de servicios (Panama)
MESES_ANUAL_PAGADOS = 10  # el plan anual cuesta 10 meses (dos meses de regalo)
PLAN_DE_PRUEBA = "profesional"
GB = 1024 ** 3

# Empresa: las personas del equipo se pueden ampliar; el precio por persona adicional es simulado tambien.
PLANES = {
    "inicio": {
        "nombre": "Inicio", "centavos_mes": 4900,
        "lema": "Para una consultora pequeña que empieza a ordenar sus expedientes.",
        "personas": 3, "expedientes_activos": 15, "almacenamiento": 5 * GB,
        "extras": [],
    },
    "profesional": {
        "nombre": "Profesional", "centavos_mes": 9900,
        "lema": "Para la consultora que lleva su cartera completa en la plataforma.",
        "personas": 10, "expedientes_activos": 60, "almacenamiento": 25 * GB,
        "extras": ["exportacion", "politica_2fa"],
    },
    "empresa": {
        "nombre": "Empresa", "centavos_mes": 19900,
        "lema": "Para consultoras grandes, con acompañamiento y sin tope práctico de expedientes.",
        "personas": 25, "expedientes_activos": None, "almacenamiento": 100 * GB,
        "extras": ["exportacion", "politica_2fa", "soporte_prioritario", "acompanamiento"],
    },
}
ORDEN = ("inicio", "profesional", "empresa")
EXTRAS_TEXTO = {
    "exportacion": "Exportación de todos los datos",
    "politica_2fa": "Dos pasos obligatorios para el equipo",
    "soporte_prioritario": "Soporte prioritario",
    "acompanamiento": "Acompañamiento de arranque",
}
CICLOS = ("mensual", "anual")
UMBRAL_AVISO = 0.8  # a partir de este porcentaje del limite se avisa


def plan(clave):
    if clave not in PLANES:
        raise KeyError(clave)
    return PLANES[clave]


def centavos_ciclo(clave, ciclo):
    """Precio de un periodo completo, sin impuesto."""
    mes = plan(clave)["centavos_mes"]
    return mes * MESES_ANUAL_PAGADOS if ciclo == "anual" else mes


def dias_ciclo(ciclo):
    return 365 if ciclo == "anual" else 30


def impuesto(centavos):
    return int(round(centavos * ITBMS))


def dinero(centavos):
    return f"US$ {centavos / 100:,.2f}"


def limites(clave):
    p = plan(clave)
    return {"personas": p["personas"], "expedientes_activos": p["expedientes_activos"],
            "almacenamiento": p["almacenamiento"]}


def tiene(clave, extra):
    return extra in plan(clave)["extras"]


def catalogo_publico():
    """Lo que ve cualquier pantalla: precios y limites, sin nada de ninguna empresa."""
    salida = []
    for c in ORDEN:
        p = PLANES[c]
        salida.append({"clave": c, "nombre": p["nombre"], "lema": p["lema"],
                       "centavos_mes": p["centavos_mes"], "centavos_anual": centavos_ciclo(c, "anual"),
                       "personas": p["personas"], "expedientes_activos": p["expedientes_activos"],
                       "almacenamiento": p["almacenamiento"],
                       "extras": [{"clave": e, "texto": EXTRAS_TEXTO[e]} for e in p["extras"]]})
    return salida


def estado_efectivo(s, ahora):
    """Estado real de la suscripcion `s` (fila de la base) en el momento `ahora`.
    Devuelve (estado, solo_lectura, dias_restantes) y no toca la base."""
    estado = s["estado"]
    if estado == "cortesia":
        return "cortesia", False, None
    fin = s["periodo_fin"]
    if estado == "prueba":
        if ahora > fin:
            return "suspendida", True, 0
        return "prueba", False, max(0, (fin - ahora).days + (1 if (fin - ahora).seconds else 0))
    if estado == "cancelada":
        if ahora > fin:
            return "suspendida", True, 0
        return "cancelada", False, max(0, (fin - ahora).days + 1)
    if estado == "suspendida":
        return "suspendida", True, 0
    limite = fin + timedelta(days=DIAS_GRACIA)
    if ahora > limite:
        return "suspendida", True, 0  # ni el cobro ni la gracia lo salvaron (aunque el planificador no haya corrido)
    if estado == "gracia":
        return "gracia", False, max(0, (limite - ahora).days + 1)
    return "activa", False, None  # activa (si ya paso el fin, el cobro automatico esta por correr)
