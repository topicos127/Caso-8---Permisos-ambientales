"""Suscripciones, facturas y cupones de cada consultora. Cobro SIMULADO (ver pasarela.py y planes.py).

Reglas que sostienen todo (acordadas en el diseño):
- Se cobra por consultora, no por persona. Clientes (promotores) y el administrador no cuentan.
- Una consultora nueva empieza con 14 dias del plan Profesional completo, sin tarjeta.
- Si un cobro falla: aviso y 3 dias de gracia con reintento diario; despues, solo lectura. NUNCA se borran datos.
- Los limites son blandos: se avisa al acercarse y solo se bloquea CREAR (expedientes, personas, archivos nuevos).
  Lo ya cargado siempre se puede ver y descargar.
- El estado de solo lectura sale de las FECHAS (planes.estado_efectivo), no de que el planificador haya corrido.
Todas las funciones reciben el cursor y la hora ("ahora"), asi las pruebas pueden mover el tiempo.
"""
import re
import secrets
import threading
import time
from datetime import datetime, timedelta

import pymysql

from . import auditoria, config, pasarela, planes
from .bd import _esquema, cursor
from .errores import ApiError
from .reglas import ahora as hora_actual

CUPON_DE_LANZAMIENTO = {"codigo": "LANZAMIENTO20", "porcentaje": 20, "meses": 12, "usos_max": 5}
FIN_CORTESIA = datetime(2099, 12, 31)
SIN_PLAN = "Esta consultora todavía no tiene un plan asignado."


def fecha_corta(valor):
    return valor.strftime("%d/%m/%Y") if valor else None


# ---------------------------------------------------------------- lectura

def obtener(cur, org_id, bloquear=False):
    cur.execute("SELECT * FROM suscripciones WHERE organizacion_id=%s" + (" FOR UPDATE" if bloquear else ""), (org_id,))
    return cur.fetchone()


def _requerir(cur, org_id, bloquear=True):
    s = obtener(cur, org_id, bloquear)
    if not s:
        raise ApiError(404, SIN_PLAN)
    return s


def uso(cur, org_id, ahora):
    """Lo que la consultora usa hoy y cuenta contra su plan."""
    activo = " AND activo=1" if _esquema["activo"] else ""
    cur.execute("SELECT COUNT(*) AS n FROM usuarios WHERE organizacion_id=%s AND rol IN ('consultor','jefe')" + activo,
                (org_id,))
    equipo = int(cur.fetchone()["n"])
    cur.execute("SELECT COUNT(*) AS n FROM invitaciones WHERE organizacion_id=%s AND rol IN ('consultor','jefe') "
                "AND usada_en IS NULL AND revocada=0 AND expira >= %s", (org_id, ahora))
    invitaciones = int(cur.fetchone()["n"])
    cur.execute("SELECT COUNT(*) AS n FROM expedientes WHERE organizacion_id=%s AND estado NOT IN ('aprobado','rechazado')",
                (org_id,))
    activos = int(cur.fetchone()["n"])
    cur.execute("SELECT COALESCE(SUM(v.archivo_tamano), 0) AS b FROM documento_versiones v "
                "JOIN documentos d ON d.id = v.documento_id JOIN expedientes e ON e.id = d.expediente_id "
                "WHERE e.organizacion_id=%s", (org_id,))
    usados = int(cur.fetchone()["b"])
    return {"personas": equipo + invitaciones, "equipo": equipo, "invitaciones": invitaciones,
            "expedientes_activos": activos, "almacenamiento": usados}


ETIQUETA = {"personas": "personas en el equipo", "expedientes_activos": "expedientes activos",
            "almacenamiento": "de almacenamiento"}


def _lleno(valor, limite):
    return limite is not None and valor >= limite


def cabe_en(u, clave):
    """Problemas (lista de textos) que impiden pasar a `clave` con el uso `u`. Vacia si cabe."""
    lim = planes.limites(clave)
    problemas = []
    if u["personas"] > lim["personas"]:
        problemas.append(f"su equipo tiene {u['personas']} personas (activas e invitaciones pendientes) y el plan "
                         f"{planes.plan(clave)['nombre']} admite {lim['personas']}")
    if lim["expedientes_activos"] is not None and u["expedientes_activos"] > lim["expedientes_activos"]:
        problemas.append(f"tiene {u['expedientes_activos']} expedientes activos y el plan admite "
                         f"{lim['expedientes_activos']}")
    if u["almacenamiento"] > lim["almacenamiento"]:
        problemas.append(f"usa {u['almacenamiento'] / planes.GB:.1f} GB y el plan admite "
                         f"{lim['almacenamiento'] // planes.GB} GB")
    return problemas


def exigir_cupo(cur, org_id, que, ahora, bytes_nuevos=0):
    """Limite blando: solo frena CREAR algo nuevo. `que`: personas | expedientes_activos | almacenamiento."""
    if not _esquema["planes"] or org_id is None:
        return
    s = obtener(cur, org_id)
    if not s:
        return  # base anterior a los planes: sin limites
    lim = planes.limites(s["plan"])[que]
    if lim is None:
        return
    u = uso(cur, org_id, ahora)
    actual = u[que]
    if que == "almacenamiento":
        excede = actual + bytes_nuevos > lim
        texto = f"{lim // planes.GB} GB"
    else:
        excede = actual >= lim
        texto = f"{lim} {ETIQUETA[que]}"
    if excede:
        nombre = planes.plan(s["plan"])["nombre"]
        raise ApiError(402, f"Su plan {nombre} incluye hasta {texto}, y ya lo alcanzó. Lo que ya cargó sigue disponible. "
                            "El director de proyectos puede cambiar de plan en Mi consultora → Plan y facturación.",
                       plan_limite=que)


def exigir_extra(cur, org_id, extra, ahora, siempre_sin_plan=False):
    """Funciones que el plan incluye o no (exportacion completa, dos pasos obligatorios). Con `siempre_sin_plan` la
    funcion queda abierta cuando la cuenta no esta pagando (cancelada o en solo lectura): los datos son de la
    consultora y deben poder bajarse siempre."""
    if not _esquema["planes"] or org_id is None:
        return
    s = obtener(cur, org_id)
    if not s or s["estado"] == "cortesia" or planes.tiene(s["plan"], extra):
        return
    estado, _, _ = planes.estado_efectivo(s, ahora)
    if siempre_sin_plan and estado in ("suspendida", "cancelada"):
        return
    desde = next(planes.plan(c)["nombre"] for c in planes.ORDEN if planes.tiene(c, extra))
    raise ApiError(402, f"«{planes.EXTRAS_TEXTO[extra]}» viene incluido desde el plan {desde}. Su plan actual es "
                        f"{planes.plan(s['plan'])['nombre']}; puede cambiarlo en Mi consultora → Plan y facturación.",
                   plan_extra=extra)


def _avisos(s, u):
    lim = planes.limites(s["plan"])
    salida = []
    for que, valor in (("personas", u["personas"]), ("expedientes_activos", u["expedientes_activos"]),
                       ("almacenamiento", u["almacenamiento"])):
        tope = lim[que]
        if tope is None:
            continue
        if valor >= tope:
            salida.append({"que": que, "nivel": "lleno", "texto": f"Llegó al límite de {ETIQUETA[que]}."})
        elif valor >= tope * planes.UMBRAL_AVISO:
            salida.append({"que": que, "nivel": "cerca", "texto": f"Está cerca del límite de {ETIQUETA[que]}."})
    return salida


def _proximo_cargo(s):
    if s["estado"] in ("cortesia", "cancelada", "suspendida", "prueba"):
        return None
    clave, ciclo = s["plan_proximo"] or s["plan"], s["ciclo_proximo"] or s["ciclo"]
    c = _cargo(clave, ciclo, s["cupon_porcentaje"], s["cupon_meses"], 0)
    return {"plan": clave, "ciclo": ciclo, "fecha": fecha_corta(s["periodo_fin"]), "total_centavos": c["total"]}


def vista(cur, org_id, ahora):
    """Todo lo que necesita la pantalla "Plan y facturacion"."""
    s = obtener(cur, org_id)
    if not s:
        return None
    estado, solo_lectura, dias = planes.estado_efectivo(s, ahora)
    u = uso(cur, org_id, ahora)
    p = planes.plan(s["plan"])
    tarjeta = None
    if s["tarjeta_token"]:
        tarjeta = {"marca": s["tarjeta_marca"], "ultimos4": s["tarjeta_ultimos4"], "vence": s["tarjeta_vence"]}
    cupon = None
    if s["cupon_codigo"] and s["cupon_meses"] > 0:
        cupon = {"codigo": s["cupon_codigo"], "porcentaje": s["cupon_porcentaje"], "meses": s["cupon_meses"]}
    return {
        "plan": s["plan"], "plan_nombre": p["nombre"], "ciclo": s["ciclo"], "estado": estado,
        "solo_lectura": solo_lectura, "dias_restantes": dias,
        "periodo_inicio": fecha_corta(s["periodo_inicio"]), "periodo_fin": fecha_corta(s["periodo_fin"]),
        "plan_proximo": s["plan_proximo"], "ciclo_proximo": s["ciclo_proximo"],
        "tarjeta": tarjeta, "cupon": cupon, "proximo_cargo": _proximo_cargo(s),
        "limites": planes.limites(s["plan"]), "uso": u, "avisos": _avisos(s, u),
        "extras": list(p["extras"]),
        "tiene_pagos": _tiene_pagos(cur, org_id),
    }


def resumen_corto(s, ahora):
    """Para /sesion y el aviso de arriba: nada que dependa de consultar mas tablas."""
    if not s:
        return None
    estado, solo_lectura, dias = planes.estado_efectivo(s, ahora)
    return {"plan": s["plan"], "plan_nombre": planes.plan(s["plan"])["nombre"], "estado": estado,
            "solo_lectura": solo_lectura, "dias_restantes": dias,
            "tiene_tarjeta": bool(s["tarjeta_token"])}


def _tiene_pagos(cur, org_id):
    cur.execute("SELECT COUNT(*) AS n FROM facturas WHERE organizacion_id=%s AND estado='pagada' AND total_centavos > 0",
                (org_id,))
    return cur.fetchone()["n"] > 0


# ---------------------------------------------------------------- alta

def crear_prueba(cur, org_id, ahora):
    cur.execute("INSERT INTO suscripciones (organizacion_id, plan, ciclo, estado, periodo_inicio, periodo_fin, "
                "fecha_creacion) VALUES (%s, %s, 'mensual', 'prueba', %s, %s, %s)",
                (org_id, planes.PLAN_DE_PRUEBA, ahora, ahora + timedelta(days=planes.DIAS_PRUEBA), ahora))
    auditoria.registrar(cur, org_id, None, "prueba_iniciada",
                        f"{planes.DIAS_PRUEBA} días del plan {planes.plan(planes.PLAN_DE_PRUEBA)['nombre']}")


def crear_cortesia(cur, org_id, ahora, clave="empresa"):
    cur.execute("INSERT INTO suscripciones (organizacion_id, plan, ciclo, estado, periodo_inicio, periodo_fin, "
                "fecha_creacion) VALUES (%s, %s, 'mensual', 'cortesia', %s, %s, %s)",
                (org_id, clave, ahora, FIN_CORTESIA, ahora))


def sembrar(cur, ahora):
    """Al arrancar: las consultoras anteriores a los planes quedan en cortesia (no se les cambia nada de golpe) y
    existe el cupon de lanzamiento. Repetirlo no cambia nada."""
    cur.execute("SELECT o.id FROM organizaciones o LEFT JOIN suscripciones s ON s.organizacion_id = o.id "
                "WHERE s.id IS NULL")
    for fila in cur.fetchall():
        crear_cortesia(cur, fila["id"], ahora)
    c = CUPON_DE_LANZAMIENTO
    cur.execute("INSERT IGNORE INTO cupones (codigo, porcentaje, meses, usos_max, fecha_creacion) "
                "VALUES (%s, %s, %s, %s, %s)", (c["codigo"], c["porcentaje"], c["meses"], c["usos_max"], ahora))


# ---------------------------------------------------------------- dinero

def _cargo(clave, ciclo, porcentaje, meses_cupon, credito):
    subtotal = planes.centavos_ciclo(clave, ciclo)
    meses_periodo = 12 if ciclo == "anual" else 1
    con_cupon = min(meses_cupon, meses_periodo) if porcentaje else 0
    por_cupon = int(round(subtotal * porcentaje / 100 * con_cupon / meses_periodo))
    descuento = min(subtotal, por_cupon + credito)
    base = subtotal - descuento
    imp = planes.impuesto(base)
    return {"subtotal": subtotal, "descuento": descuento, "cupon": por_cupon, "credito": credito,
            "itbms": imp, "total": base + imp, "meses_cupon": con_cupon}


def _factura(cur, org_id, concepto, clave, ciclo, cargo, resultado, tarjeta4, inicio, fin, ahora):
    estado = "pagada" if resultado["aprobado"] else "fallida"
    cur.execute("INSERT INTO facturas (organizacion_id, numero, concepto, plan, ciclo, subtotal_centavos, "
                "descuento_centavos, itbms_centavos, total_centavos, estado, referencia, motivo, tarjeta_ultimos4, "
                "periodo_inicio, periodo_fin, fecha) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (org_id, "TMP-" + secrets.token_hex(8), concepto[:200], clave, ciclo, cargo["subtotal"],
                 cargo["descuento"], cargo["itbms"], cargo["total"], estado, resultado["referencia"],
                 None if resultado["aprobado"] else resultado["mensaje"][:200], tarjeta4, inicio, fin, ahora))
    numero = f"APTO-{ahora.year}-{cur.lastrowid:06d}"
    cur.execute("UPDATE facturas SET numero=%s WHERE id=%s", (numero, cur.lastrowid))
    return numero


def _concepto(clave, ciclo, cargo):
    base = f"Plan {planes.plan(clave)['nombre']} — {'anual' if ciclo == 'anual' else 'mensual'}"
    partes = []
    if cargo["cupon"]:
        partes.append(f"cupón −{planes.dinero(cargo['cupon'])}")
    if cargo["credito"]:
        partes.append(f"crédito por el plan anterior −{planes.dinero(cargo['credito'])}")
    return base + (" (" + ", ".join(partes) + ")" if partes else "")


def _aplicar_cobro(cur, s, clave, ciclo, ahora, credito=0, usuario_id=None, inicio=None, gasta_cupon=True):
    """Cobra el periodo `clave/ciclo` con la tarjeta guardada. Si se aprueba, deja la suscripcion activa y vigente.
    `gasta_cupon=False` en una mejora de plan a mitad de periodo: es el mismo mes, no debe descontarse dos veces.
    Devuelve (resultado_de_la_pasarela, cargo, numero_de_factura)."""
    cargo = _cargo(clave, ciclo, s["cupon_porcentaje"] if s["cupon_meses"] > 0 else 0, s["cupon_meses"], credito)
    resultado = pasarela.cobrar(s["tarjeta_token"], cargo["total"])
    inicio = inicio or ahora
    fin = inicio + timedelta(days=planes.dias_ciclo(ciclo))
    numero = None
    if resultado["aprobado"]:
        numero = _factura(cur, s["organizacion_id"], _concepto(clave, ciclo, cargo), clave, ciclo, cargo, resultado,
                          s["tarjeta_ultimos4"], inicio, fin, ahora)
        quedan = max(0, s["cupon_meses"] - (cargo["meses_cupon"] if gasta_cupon else 0))
        cur.execute("UPDATE suscripciones SET plan=%s, ciclo=%s, estado='activa', periodo_inicio=%s, periodo_fin=%s, "
                    "plan_proximo=NULL, ciclo_proximo=NULL, intentos=0, ultimo_intento=NULL, cupon_meses=%s, "
                    "cupon_codigo=IF(%s > 0, cupon_codigo, NULL), cupon_porcentaje=IF(%s > 0, cupon_porcentaje, 0) "
                    "WHERE id=%s", (clave, ciclo, inicio, fin, quedan, quedan, quedan, s["id"]))
    return resultado, cargo, numero


# ---------------------------------------------------------------- acciones de la persona titular

def guardar_tarjeta(cur, org_id, numero, mes, anio, cvc, ahora, usuario_id=None):
    s = _requerir(cur, org_id)
    if s["estado"] == "cortesia":
        raise ApiError(409, "Esta consultora tiene una cuenta de cortesía: no necesita tarjeta.")
    try:
        t = pasarela.registrar_tarjeta(numero, mes, anio, cvc, ahora.date())
    except pasarela.TarjetaInvalida as e:
        raise ApiError(400, str(e))
    cur.execute("UPDATE suscripciones SET tarjeta_token=%s, tarjeta_marca=%s, tarjeta_ultimos4=%s, tarjeta_vence=%s "
                "WHERE id=%s", (t["token"], t["marca"], t["ultimos4"], f"{t['mes']:02d}/{t['anio']}", s["id"]))
    auditoria.registrar(cur, org_id, usuario_id, "tarjeta_guardada", f"{t['marca']} terminada en {t['ultimos4']}")
    return {"marca": t["marca"], "ultimos4": t["ultimos4"], "vence": f"{t['mes']:02d}/{t['anio']}"}


def quitar_tarjeta(cur, org_id, ahora, usuario_id=None):
    s = _requerir(cur, org_id)
    efectivo, _, _ = planes.estado_efectivo(s, ahora)
    if efectivo in ("activa", "gracia"):
        raise ApiError(409, "Su suscripción se renueva sola con esa tarjeta. Cancele la renovación primero o "
                            "reemplace la tarjeta por otra.")
    cur.execute("UPDATE suscripciones SET tarjeta_token=NULL, tarjeta_marca=NULL, tarjeta_ultimos4=NULL, "
                "tarjeta_vence=NULL WHERE id=%s", (s["id"],))
    auditoria.registrar(cur, org_id, usuario_id, "tarjeta_quitada", "")


def _validar_eleccion(clave, ciclo):
    if clave not in planes.PLANES:
        raise ApiError(400, "Ese plan no existe.")
    if ciclo not in planes.CICLOS:
        raise ApiError(400, "Elija pago mensual o anual.")


def _cobro_o_error(resultado):
    if not resultado["aprobado"]:
        raise ApiError(402, f"{resultado['mensaje']} No se hizo ningún cargo. Pruebe con otra tarjeta.",
                       pago_rechazado=True, codigo=resultado["codigo"])


def suscribirse(cur, org_id, clave, ciclo, ahora, usuario_id=None):
    """De la prueba (o de una suscripcion cancelada o suspendida) a un plan de pago, cobrando ya."""
    _validar_eleccion(clave, ciclo)
    s = _requerir(cur, org_id)
    if s["estado"] == "cortesia":
        raise ApiError(409, "Esta consultora tiene una cuenta de cortesía: no necesita suscripción.")
    efectivo, _, _ = planes.estado_efectivo(s, ahora)
    if efectivo in ("activa", "gracia"):
        raise ApiError(409, "Ya tiene una suscripción activa. Use «Cambiar de plan».")
    if not s["tarjeta_token"]:
        raise ApiError(400, "Agregue una tarjeta para suscribirse.")
    problemas = cabe_en(uso(cur, org_id, ahora), clave)
    if problemas:
        raise ApiError(409, "No puede elegir ese plan todavía: " + "; ".join(problemas) + ".")
    resultado, cargo, numero = _aplicar_cobro(cur, s, clave, ciclo, ahora)
    _cobro_o_error(resultado)
    auditoria.registrar(cur, org_id, usuario_id, "plan_suscrito",
                        f"{planes.plan(clave)['nombre']} {ciclo} · {numero} · {planes.dinero(cargo['total'])}")
    return {"factura": numero, "total_centavos": cargo["total"]}


def _credito(s, ahora):
    """Lo que sobra del periodo ya pagado, para descontarlo al subir de plan."""
    if s["estado"] != "activa":
        return 0
    total = (s["periodo_fin"] - s["periodo_inicio"]).total_seconds()
    restante = (s["periodo_fin"] - ahora).total_seconds()
    if total <= 0 or restante <= 0:
        return 0
    return int(planes.centavos_ciclo(s["plan"], s["ciclo"]) * min(1.0, restante / total))


def _es_subida(s, clave, ciclo):
    if clave != s["plan"]:
        return planes.plan(clave)["centavos_mes"] > planes.plan(s["plan"])["centavos_mes"]
    return s["ciclo"] == "mensual" and ciclo == "anual"


def cambiar(cur, org_id, clave, ciclo, ahora, usuario_id=None):
    """Subir de plan se cobra ya (con el credito del tiempo que sobraba); bajar se aplica en la renovacion y solo
    si lo que usa hoy cabe en el plan menor."""
    _validar_eleccion(clave, ciclo)
    s = _requerir(cur, org_id)
    efectivo, _, _ = planes.estado_efectivo(s, ahora)
    if efectivo not in ("activa", "gracia"):
        raise ApiError(409, "Primero suscríbase a un plan.")
    if clave == s["plan"] and ciclo == s["ciclo"]:
        cur.execute("UPDATE suscripciones SET plan_proximo=NULL, ciclo_proximo=NULL WHERE id=%s", (s["id"],))
        return {"programado": False, "mensaje": "Se mantiene su plan actual."}
    if _es_subida(s, clave, ciclo):
        if not s["tarjeta_token"]:
            raise ApiError(400, "Agregue una tarjeta para cambiar de plan.")
        resultado, cargo, numero = _aplicar_cobro(cur, s, clave, ciclo, ahora, credito=_credito(s, ahora),
                                                  usuario_id=usuario_id, gasta_cupon=False)
        _cobro_o_error(resultado)
        auditoria.registrar(cur, org_id, usuario_id, "plan_cambiado",
                            f"{planes.plan(clave)['nombre']} {ciclo} · {numero} · {planes.dinero(cargo['total'])}")
        return {"programado": False, "factura": numero, "total_centavos": cargo["total"]}
    problemas = cabe_en(uso(cur, org_id, ahora), clave)
    if problemas:
        raise ApiError(409, "Para pasar a ese plan primero reduzca el uso: " + "; ".join(problemas) + ".")
    cur.execute("UPDATE suscripciones SET plan_proximo=%s, ciclo_proximo=%s WHERE id=%s", (clave, ciclo, s["id"]))
    auditoria.registrar(cur, org_id, usuario_id, "plan_programado",
                        f"{planes.plan(clave)['nombre']} {ciclo} desde {fecha_corta(s['periodo_fin'])}")
    return {"programado": True, "desde": fecha_corta(s["periodo_fin"])}


def cancelar(cur, org_id, ahora, usuario_id=None):
    s = _requerir(cur, org_id)
    efectivo, _, _ = planes.estado_efectivo(s, ahora)
    if s["estado"] == "cortesia":
        raise ApiError(409, "Esta consultora tiene una cuenta de cortesía.")
    if efectivo not in ("prueba", "activa", "gracia"):
        raise ApiError(409, "No hay una suscripción para cancelar.")
    cur.execute("UPDATE suscripciones SET estado='cancelada', plan_proximo=NULL, ciclo_proximo=NULL WHERE id=%s", (s["id"],))
    auditoria.registrar(cur, org_id, usuario_id, "plan_cancelado", f"vigente hasta {fecha_corta(s['periodo_fin'])}")
    return {"hasta": fecha_corta(s["periodo_fin"])}


def reactivar(cur, org_id, ahora, usuario_id=None):
    s = _requerir(cur, org_id)
    efectivo, _, _ = planes.estado_efectivo(s, ahora)
    if s["estado"] != "cancelada" or efectivo != "cancelada":
        raise ApiError(409, "Solo se puede reactivar una suscripción cancelada que aún está vigente.")
    nuevo = "activa" if _tiene_pagos(cur, org_id) else "prueba"
    cur.execute("UPDATE suscripciones SET estado=%s WHERE id=%s", (nuevo, s["id"]))
    auditoria.registrar(cur, org_id, usuario_id, "plan_reactivado", "")
    return {"estado": nuevo}


def reintentar(cur, org_id, ahora, usuario_id=None):
    """«Pagar ahora» cuando el ultimo cobro fallo (despues de corregir la tarjeta)."""
    s = _requerir(cur, org_id)
    if s["estado"] != "gracia":
        raise ApiError(409, "No hay ningún pago pendiente.")
    clave, ciclo = s["plan_proximo"] or s["plan"], s["ciclo_proximo"] or s["ciclo"]
    resultado, cargo, numero = _aplicar_cobro(cur, s, clave, ciclo, ahora, usuario_id=usuario_id,
                                              inicio=s["periodo_fin"])
    if not resultado["aprobado"]:
        cur.execute("UPDATE suscripciones SET intentos = intentos + 1, ultimo_intento=%s WHERE id=%s", (ahora, s["id"]))
    _cobro_o_error(resultado)
    auditoria.registrar(cur, org_id, usuario_id, "cobro_renovado", f"{numero} · {planes.dinero(cargo['total'])}")
    return {"factura": numero, "total_centavos": cargo["total"]}


def canjear_cupon(cur, org_id, codigo, ahora, usuario_id=None):
    codigo = (codigo or "").strip().upper()
    if not codigo:
        raise ApiError(400, "Escriba el código del cupón.")
    s = _requerir(cur, org_id)
    if s["estado"] == "cortesia":
        raise ApiError(409, "Esta consultora tiene una cuenta de cortesía: no necesita cupón.")
    cur.execute("SELECT * FROM cupones WHERE codigo=%s FOR UPDATE", (codigo,))
    c = cur.fetchone()
    if not c or not c["activo"] or (c["vence"] and c["vence"] < ahora):
        raise ApiError(404, "Ese cupón no existe o ya no está disponible.")
    if c["usos"] >= c["usos_max"]:
        raise ApiError(409, "Ese cupón ya alcanzó su límite de usos.")
    if s["cupon_meses"] > 0:
        raise ApiError(409, "Su consultora ya tiene un cupón vigente.")
    cur.execute("SELECT id FROM cupon_canjes WHERE cupon_id=%s AND organizacion_id=%s", (c["id"], org_id))
    if cur.fetchone():
        raise ApiError(409, "Su consultora ya usó ese cupón.")
    cur.execute("INSERT INTO cupon_canjes (cupon_id, organizacion_id, fecha) VALUES (%s, %s, %s)", (c["id"], org_id, ahora))
    cur.execute("UPDATE cupones SET usos = usos + 1 WHERE id=%s", (c["id"],))
    cur.execute("UPDATE suscripciones SET cupon_codigo=%s, cupon_porcentaje=%s, cupon_meses=%s WHERE id=%s",
                (c["codigo"], c["porcentaje"], c["meses"], s["id"]))
    auditoria.registrar(cur, org_id, usuario_id, "cupon_canjeado", f"{c['codigo']} −{c['porcentaje']}% por {c['meses']} meses")
    return {"codigo": c["codigo"], "porcentaje": c["porcentaje"], "meses": c["meses"]}


def facturas(cur, org_id, limite=100):
    cur.execute("SELECT numero, concepto, plan, ciclo, subtotal_centavos, descuento_centavos, itbms_centavos, "
                "total_centavos, estado, motivo, tarjeta_ultimos4, periodo_inicio, periodo_fin, fecha "
                "FROM facturas WHERE organizacion_id=%s ORDER BY id DESC LIMIT %s", (org_id, limite))
    filas = cur.fetchall()
    for f in filas:
        for k in ("periodo_inicio", "periodo_fin", "fecha"):
            f[k] = fecha_corta(f[k])
    return filas


# ---------------------------------------------------------------- renovacion automatica

def _renovar(cur, s, ahora):
    """Un intento de renovacion de la suscripcion bloqueada `s`. Devuelve un texto con lo que paso."""
    org_id = s["organizacion_id"]
    clave, ciclo = s["plan"], s["ciclo"]
    if s["plan_proximo"]:
        # El plan menor solo entra si lo que usa hoy cabe; si no, sigue en el actual.
        if not cabe_en(uso(cur, org_id, ahora), s["plan_proximo"]):
            clave, ciclo = s["plan_proximo"], s["ciclo_proximo"] or ciclo
    resultado, cargo, numero = _aplicar_cobro(cur, s, clave, ciclo, ahora, inicio=s["periodo_fin"])
    if resultado["aprobado"]:
        auditoria.registrar(cur, org_id, None, "cobro_renovado", f"{numero} · {planes.dinero(cargo['total'])}")
        return "renovada"
    _factura(cur, org_id, _concepto(clave, ciclo, cargo), clave, ciclo, cargo, resultado, s["tarjeta_ultimos4"],
             s["periodo_fin"], s["periodo_fin"] + timedelta(days=planes.dias_ciclo(ciclo)), ahora)
    cur.execute("UPDATE suscripciones SET estado='gracia', intentos = intentos + 1, ultimo_intento=%s WHERE id=%s",
                (ahora, s["id"]))
    auditoria.registrar(cur, org_id, None, "cobro_fallido", resultado["mensaje"])
    return "fallida"


def procesar_una(cur, org_id, ahora):
    """Aplica la regla de renovacion a una consultora. Devuelve lo que hizo: renovada, fallida, suspendida o nada."""
    s = obtener(cur, org_id, bloquear=True)
    if not s or s["estado"] == "cortesia":
        return "nada"
    limite_gracia = s["periodo_fin"] + timedelta(days=planes.DIAS_GRACIA)
    if s["estado"] in ("prueba", "cancelada"):
        if ahora > s["periodo_fin"]:
            cur.execute("UPDATE suscripciones SET estado='suspendida' WHERE id=%s", (s["id"],))
            return "suspendida"
        return "nada"
    if s["estado"] == "suspendida" or ahora <= s["periodo_fin"]:
        return "nada"
    if ahora > limite_gracia:
        cur.execute("UPDATE suscripciones SET estado='suspendida' WHERE id=%s", (s["id"],))
        auditoria.registrar(cur, org_id, None, "plan_suspendido", "sin pago: solo lectura")
        return "suspendida"
    if s["estado"] == "gracia" and s["ultimo_intento"] and ahora - s["ultimo_intento"] < timedelta(hours=24):
        return "nada"  # un reintento por dia durante la gracia
    return _renovar(cur, s, ahora)


def procesar(ahora=None):
    """Recorre las suscripciones vencidas y las renueva (o las pasa a gracia / suspendida). Lo corre el
    planificador cada tanto; tambien se puede llamar a mano. Cada consultora en su propia transaccion."""
    ahora = ahora or hora_actual()
    with cursor() as cur:
        cur.execute("SELECT organizacion_id FROM suscripciones WHERE estado IN ('prueba','activa','gracia','cancelada') "
                    "AND periodo_fin < %s", (ahora,))
        pendientes = [f["organizacion_id"] for f in cur.fetchall()]
    resumen = {"renovada": 0, "fallida": 0, "suspendida": 0, "nada": 0}
    for org_id in pendientes:
        try:
            with cursor() as cur:
                resumen[procesar_una(cur, org_id, ahora)] += 1
        except pymysql.MySQLError as e:
            print(f"AVISO: no se pudo procesar la suscripción de la empresa {org_id}: {e!r}", flush=True)
    return resumen


def adelantar(cur, org_id, dias):
    """SOLO PARA DEMOSTRACIONES Y PRUEBAS: mueve las fechas de la suscripcion `dias` hacia atras, como si ese
    tiempo hubiera pasado. El estado efectivo sigue leyendo la hora real."""
    s = _requerir(cur, org_id)
    cur.execute("UPDATE suscripciones SET periodo_inicio = DATE_SUB(periodo_inicio, INTERVAL %s DAY), "
                "periodo_fin = DATE_SUB(periodo_fin, INTERVAL %s DAY), "
                "ultimo_intento = IF(ultimo_intento IS NULL, NULL, DATE_SUB(ultimo_intento, INTERVAL %s DAY)) "
                "WHERE id=%s", (dias, dias, dias, s["id"]))


# ---------------------------------------------------------------- planificador

_planificador = {"hilo": None}
INTERVALO_SEGUNDOS = 1800


def iniciar_planificador():
    if _planificador["hilo"] is not None or not config.COBRO_AUTOMATICO:
        return

    def bucle():
        from .bd import _estado_bd
        while True:
            time.sleep(INTERVALO_SEGUNDOS)
            if not _estado_bd["lista"]:
                continue
            try:
                r = procesar()
                if r["renovada"] or r["fallida"] or r["suspendida"]:
                    print(f"Cobros simulados: {r}", flush=True)
            except Exception as e:  # noqa: BLE001 - el planificador nunca debe morir
                print(f"AVISO: falló la revisión de cobros: {e!r}", flush=True)

    hilo = threading.Thread(target=bucle, name="cobro-simulado", daemon=True)
    hilo.start()
    _planificador["hilo"] = hilo


# ---------------------------------------------------------------- administracion de la plataforma

DIAS_POR_VENCER = 5  # una prueba que termina en tantos dias o menos se marca "por vencer"


def _mensual_neto(s):
    """Lo que esta suscripcion aporta por mes (sin impuesto), con su cupon si todavia lo tiene."""
    mes = planes.plan(s["plan"])["centavos_mes"]
    base = planes.centavos_ciclo(s["plan"], "anual") / 12 if s["ciclo"] == "anual" else mes
    if s["cupon_meses"] > 0 and s["cupon_porcentaje"]:
        base = base * (100 - s["cupon_porcentaje"]) / 100
    return int(round(base))


def panel(cur, ahora):
    """Tablero de la administracion: ingresos simulados, consultoras por plan y estado y lo que pide atencion."""
    cur.execute("SELECT s.*, o.nombre, o.activa FROM suscripciones s JOIN organizaciones o ON o.id = s.organizacion_id "
                "ORDER BY o.nombre")
    filas = cur.fetchall()
    empresas, por_plan, por_estado = [], {c: 0 for c in planes.ORDEN}, {}
    mrr = 0
    for s in filas:
        estado, solo_lectura, dias = planes.estado_efectivo(s, ahora)
        u = uso(cur, s["organizacion_id"], ahora)
        if estado in ("activa", "gracia"):
            mrr += _mensual_neto(s)
            por_plan[s["plan"]] += 1
        por_estado[estado] = por_estado.get(estado, 0) + 1
        empresas.append({
            "id": s["organizacion_id"], "nombre": s["nombre"], "activa": bool(s["activa"]), "plan": s["plan"],
            "plan_nombre": planes.plan(s["plan"])["nombre"], "ciclo": s["ciclo"], "estado": estado,
            "dias_restantes": dias, "periodo_fin": fecha_corta(s["periodo_fin"]) if estado != "cortesia" else None,
            "plan_proximo": s["plan_proximo"], "tarjeta_ultimos4": s["tarjeta_ultimos4"],
            "cupon": s["cupon_codigo"] if s["cupon_meses"] > 0 else None,
            "uso": u, "limites": planes.limites(s["plan"]),
        })
    cur.execute("SELECT COALESCE(SUM(CASE WHEN estado='pagada' THEN total_centavos END), 0) AS cobrado, "
                "COALESCE(SUM(estado='fallida'), 0) AS fallidas, COALESCE(SUM(estado='pagada'), 0) AS pagadas "
                "FROM facturas WHERE fecha >= %s", (ahora - timedelta(days=30),))
    f = cur.fetchone()
    return {
        "mrr_centavos": mrr, "arr_centavos": mrr * 12,
        "cobrado_30d_centavos": int(f["cobrado"]), "pagos_30d": int(f["pagadas"]), "fallidos_30d": int(f["fallidas"]),
        "por_plan": por_plan, "por_estado": por_estado,
        "pruebas_por_vencer": [e for e in empresas if e["estado"] == "prueba" and e["dias_restantes"] is not None
                               and e["dias_restantes"] <= DIAS_POR_VENCER],
        "pagos_pendientes": [e for e in empresas if e["estado"] == "gracia"],
        "en_solo_lectura": [e for e in empresas if e["estado"] == "suspendida"],
        "empresas": empresas,
    }


def ajustar(cur, org_id, accion, datos, ahora, admin_id):
    """Ajustes de la administracion sobre una consultora (sin cobrar nada). Devuelve el texto de lo que hizo."""
    s = _requerir(cur, org_id)
    efectivo, _, _ = planes.estado_efectivo(s, ahora)

    def nombre(c):
        return planes.plan(c)["nombre"]

    if accion == "cortesia":
        clave = datos.get("plan") or "empresa"
        if clave not in planes.PLANES:
            raise ApiError(400, "Ese plan no existe.")
        cur.execute("UPDATE suscripciones SET plan=%s, estado='cortesia', periodo_fin=%s, plan_proximo=NULL, "
                    "ciclo_proximo=NULL, intentos=0, ultimo_intento=NULL WHERE id=%s", (clave, FIN_CORTESIA, s["id"]))
        texto = f"cuenta de cortesía con el plan {nombre(clave)}"
    elif accion == "quitar_cortesia":
        if s["estado"] != "cortesia":
            raise ApiError(409, "Esta consultora no tiene una cuenta de cortesía.")
        cur.execute("UPDATE suscripciones SET plan=%s, ciclo='mensual', estado='prueba', periodo_inicio=%s, "
                    "periodo_fin=%s WHERE id=%s", (planes.PLAN_DE_PRUEBA, ahora, ahora + timedelta(days=planes.DIAS_PRUEBA),
                                                    s["id"]))
        texto = f"cortesía terminada: empieza una prueba de {planes.DIAS_PRUEBA} días"
    elif accion == "extender_prueba":
        dias = datos.get("dias")
        if isinstance(dias, bool) or not isinstance(dias, int) or not 1 <= dias <= 60:
            raise ApiError(400, "Indique cuántos días extender (de 1 a 60).")
        if s["estado"] == "cortesia" or efectivo in ("activa", "gracia"):
            raise ApiError(409, "Esta consultora ya tiene un plan vigente: no hace falta extender una prueba.")
        inicio = s["periodo_inicio"] if efectivo == "prueba" else ahora
        fin = max(s["periodo_fin"], ahora) + timedelta(days=dias)
        cur.execute("UPDATE suscripciones SET plan=%s, ciclo='mensual', estado='prueba', periodo_inicio=%s, periodo_fin=%s, "
                    "plan_proximo=NULL, ciclo_proximo=NULL WHERE id=%s", (planes.PLAN_DE_PRUEBA, inicio, fin, s["id"]))
        texto = f"prueba extendida {dias} días (hasta el {fecha_corta(fin)})"
    elif accion == "cambiar_plan":
        clave = datos.get("plan")
        if clave not in planes.PLANES:
            raise ApiError(400, "Ese plan no existe.")
        if clave == s["plan"]:
            raise ApiError(409, "Ya está en ese plan.")
        cur.execute("UPDATE suscripciones SET plan=%s, plan_proximo=NULL, ciclo_proximo=NULL WHERE id=%s", (clave, s["id"]))
        texto = f"plan cambiado a {nombre(clave)} sin cobro (antes {nombre(s['plan'])})"
    else:
        raise ApiError(400, "Acción no reconocida.")
    auditoria.registrar(cur, org_id, admin_id, "plan_admin", texto)
    return texto


def listar_cupones(cur):
    cur.execute("SELECT id, codigo, porcentaje, meses, usos_max, usos, activo, vence FROM cupones ORDER BY id DESC")
    filas = cur.fetchall()
    for c in filas:
        c["activo"] = bool(c["activo"])
        c["vence"] = fecha_corta(c["vence"])
    return filas


def _entero_en(datos, campo, minimo, maximo, texto):
    v = datos.get(campo)
    if isinstance(v, bool) or not isinstance(v, int) or not minimo <= v <= maximo:
        raise ApiError(400, texto)
    return v


def crear_cupon(cur, datos, ahora):
    codigo = str(datos.get("codigo") or "").strip().upper()
    if not re.fullmatch(r"[A-Z0-9_-]{3,30}", codigo):
        raise ApiError(400, "El código debe tener de 3 a 30 letras, números, guion o guion bajo.")
    porcentaje = _entero_en(datos, "porcentaje", 1, 100, "El descuento va de 1 a 100 %.")
    meses = _entero_en(datos, "meses", 1, 36, "La duración va de 1 a 36 meses.")
    usos = _entero_en(datos, "usos_max", 1, 10000, "Los usos van de 1 a 10 000.")
    vence = None
    if datos.get("vence"):
        try:
            vence = datetime.strptime(str(datos["vence"]), "%Y-%m-%d").replace(hour=23, minute=59, second=59)
        except ValueError:
            raise ApiError(400, "La fecha de vencimiento debe ser AAAA-MM-DD.")
    try:
        cur.execute("INSERT INTO cupones (codigo, porcentaje, meses, usos_max, vence, fecha_creacion) "
                    "VALUES (%s, %s, %s, %s, %s, %s)", (codigo, porcentaje, meses, usos, vence, ahora))
    except pymysql.err.IntegrityError:
        raise ApiError(409, "Ya existe un cupón con ese código.")
    return codigo


def activar_cupon(cur, cupon_id, activo):
    cur.execute("SELECT id FROM cupones WHERE id=%s", (cupon_id,))
    if not cur.fetchone():
        raise ApiError(404, "Cupón no encontrado.")
    cur.execute("UPDATE cupones SET activo=%s WHERE id=%s", (activo, cupon_id))
