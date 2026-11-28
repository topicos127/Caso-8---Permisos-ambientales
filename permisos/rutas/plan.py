"""Plan y facturacion de la consultora (cobro SIMULADO: ningun cobro es real).

Lo ve cualquier director de proyectos de la empresa; cambiar el plan, la tarjeta o cancelar es solo del titular
de la cuenta (el mismo criterio que invitar a otros directores). Los datos de la tarjeta se validan y se descartan:
solo se guarda la marca, los ultimos 4 digitos y un identificador opaco.
"""
from flask import Blueprint, g, jsonify, request

from .. import limitador, pasarela, planes, suscripciones
from ..bd import _esquema, cursor
from ..errores import ApiError
from ..reglas import ahora
from ..seguridad import requiere_admin, requiere_login
from ..utiles import texto
from .empresa import _director, es_titular

bp = Blueprint("plan", __name__)

AVISO_DEMO = "Modo demostración: ningún cobro es real. Use las tarjetas de prueba que se muestran."


def _director_con_planes():
    u = _director()
    if not _esquema["planes"]:
        raise ApiError(503, "Los planes aún no están disponibles: falta actualizar la base de datos.")
    return u


def _titular(cur, u):
    if not es_titular(cur, u):
        raise ApiError(403, "Solo el titular de la cuenta puede cambiar el plan, la tarjeta o cancelar.")


def _clave_de_tarjeta(u):
    return f"tarjeta:{u['organizacion_id']}"


def _eleccion(data):
    return texto(data, "plan", 20), texto(data, "ciclo", 10, obligatorio=False) or "mensual"


@bp.route("/plan", methods=["GET"])
@requiere_login
def ver_plan():
    u = _director_con_planes()
    with cursor() as cur:
        ahora_ = ahora()
        if not suscripciones.obtener(cur, u["organizacion_id"]):
            suscripciones.crear_cortesia(cur, u["organizacion_id"], ahora_)  # empresa anterior a los planes
        s = suscripciones.vista(cur, u["organizacion_id"], ahora_)
        titular = es_titular(cur, u)
    return jsonify({"suscripcion": s, "catalogo": planes.catalogo_publico(), "es_titular": titular,
                    "tarjetas_de_prueba": pasarela.TARJETAS_DE_PRUEBA, "dias_prueba": planes.DIAS_PRUEBA,
                    "itbms": planes.ITBMS, "aviso_demo": AVISO_DEMO}), 200


@bp.route("/plan/facturas", methods=["GET"])
@requiere_login
def listar_facturas():
    u = _director_con_planes()
    with cursor() as cur:
        filas = suscripciones.facturas(cur, u["organizacion_id"])
        cur.execute("SELECT nombre, razon_social, ruc FROM organizaciones WHERE id=%s", (u["organizacion_id"],)) \
            if _esquema["org_perfil"] else cur.execute("SELECT nombre FROM organizaciones WHERE id=%s",
                                                       (u["organizacion_id"],))
        empresa = cur.fetchone()
    return jsonify({"facturas": filas, "empresa": empresa, "aviso_demo": AVISO_DEMO}), 200


@bp.route("/plan/tarjeta", methods=["POST"])
@requiere_login
def guardar_tarjeta():
    u = _director_con_planes()
    clave = _clave_de_tarjeta(u)
    if limitador.bloqueado(clave):
        raise ApiError(429, "Demasiados intentos con la tarjeta. Espere unos minutos e inténtelo de nuevo.")
    data = request.get_json(silent=True) or {}
    try:
        with cursor() as cur:
            _titular(cur, u)
            t = suscripciones.guardar_tarjeta(cur, u["organizacion_id"], data.get("numero"), data.get("mes"),
                                              data.get("anio"), data.get("cvc"), ahora(), u["id"])
    except ApiError as e:
        if e.status == 400:
            limitador.anotar_fallo(clave)
        raise
    return jsonify({"ok": True, "tarjeta": t, "mensaje": f"Tarjeta terminada en {t['ultimos4']} guardada."}), 200


@bp.route("/plan/tarjeta", methods=["DELETE"])
@requiere_login
def quitar_tarjeta():
    u = _director_con_planes()
    with cursor() as cur:
        _titular(cur, u)
        suscripciones.quitar_tarjeta(cur, u["organizacion_id"], ahora(), u["id"])
    return jsonify({"ok": True, "mensaje": "Tarjeta eliminada."}), 200


def _contar_rechazo(u, e):
    if e.extra.get("pago_rechazado"):
        limitador.anotar_fallo(_clave_de_tarjeta(u))


@bp.route("/plan/suscribirse", methods=["POST"])
@requiere_login
def suscribirse():
    u = _director_con_planes()
    clave, ciclo = _eleccion(request.get_json(silent=True) or {})
    try:
        with cursor() as cur:
            _titular(cur, u)
            r = suscripciones.suscribirse(cur, u["organizacion_id"], clave, ciclo, ahora(), u["id"])
    except ApiError as e:
        _contar_rechazo(u, e)
        raise
    return jsonify({"ok": True, **r, "mensaje": f"Listo: ya está en el plan {planes.plan(clave)['nombre']}. "
                                                 f"Se cobraron {planes.dinero(r['total_centavos'])} (simulado)."}), 200


@bp.route("/plan/cambiar", methods=["POST"])
@requiere_login
def cambiar():
    u = _director_con_planes()
    clave, ciclo = _eleccion(request.get_json(silent=True) or {})
    try:
        with cursor() as cur:
            _titular(cur, u)
            r = suscripciones.cambiar(cur, u["organizacion_id"], clave, ciclo, ahora(), u["id"])
    except ApiError as e:
        _contar_rechazo(u, e)
        raise
    if r.get("programado"):
        mensaje = f"Listo: pasará al plan {planes.plan(clave)['nombre']} el {r['desde']}, cuando termine el periodo ya pagado."
    elif r.get("factura"):
        mensaje = (f"Listo: ya está en el plan {planes.plan(clave)['nombre']}. Se cobraron "
                   f"{planes.dinero(r['total_centavos'])} (simulado), descontando lo que le quedaba del plan anterior.")
    else:
        mensaje = r.get("mensaje", "Listo.")
    return jsonify({"ok": True, **r, "mensaje": mensaje}), 200


@bp.route("/plan/cancelar", methods=["POST"])
@requiere_login
def cancelar():
    u = _director_con_planes()
    with cursor() as cur:
        _titular(cur, u)
        r = suscripciones.cancelar(cur, u["organizacion_id"], ahora(), u["id"])
    return jsonify({"ok": True, **r, "mensaje": f"No se renovará. Su plan sigue vigente hasta el {r['hasta']} y sus datos "
                                                 "se conservan siempre."}), 200


@bp.route("/plan/reactivar", methods=["POST"])
@requiere_login
def reactivar():
    u = _director_con_planes()
    with cursor() as cur:
        _titular(cur, u)
        r = suscripciones.reactivar(cur, u["organizacion_id"], ahora(), u["id"])
    return jsonify({"ok": True, **r, "mensaje": "Suscripción reactivada."}), 200


@bp.route("/plan/reintentar", methods=["POST"])
@requiere_login
def reintentar():
    u = _director_con_planes()
    try:
        with cursor() as cur:
            _titular(cur, u)
            r = suscripciones.reintentar(cur, u["organizacion_id"], ahora(), u["id"])
    except ApiError as e:
        _contar_rechazo(u, e)
        raise
    return jsonify({"ok": True, **r, "mensaje": f"Pago recibido: {planes.dinero(r['total_centavos'])} (simulado)."}), 200


@bp.route("/plan/cupon", methods=["POST"])
@requiere_login
def canjear_cupon():
    u = _director_con_planes()
    clave = f"cupon:{u['organizacion_id']}"
    if limitador.bloqueado(clave):
        raise ApiError(429, "Demasiados intentos con cupones. Espere unos minutos.")
    data = request.get_json(silent=True) or {}
    try:
        with cursor() as cur:
            _titular(cur, u)
            c = suscripciones.canjear_cupon(cur, u["organizacion_id"], texto(data, "codigo", 30, obligatorio=False),
                                            ahora(), u["id"])
    except ApiError as e:
        if e.status in (404, 409):
            limitador.anotar_fallo(clave)
        raise
    return jsonify({"ok": True, **c, "mensaje": f"Cupón {c['codigo']} aplicado: {c['porcentaje']}% de descuento durante "
                                                 f"{c['meses']} meses."}), 200


# ---------- Solo para demostraciones y pruebas (administrador de la plataforma) ----------

@bp.route("/plataforma/suscripciones/<int:org_id>/simular", methods=["POST"])
@requiere_admin
def simular_paso_del_tiempo(org_id):
    """Mueve las fechas de la suscripcion hacia atras `dias` dias y corre el cobro automatico de esa empresa, para
    mostrar en una demo (o probar) una renovacion, un cobro rechazado, la gracia y el solo lectura sin esperar."""
    data = request.get_json(silent=True) or {}
    dias = data.get("dias", 0)
    if isinstance(dias, bool) or not isinstance(dias, int) or not 0 <= dias <= 400:
        raise ApiError(400, "Indique cuántos días simular (de 0 a 400).")
    hechos = []
    with cursor() as cur:
        suscripciones.adelantar(cur, org_id, dias)
    for _ in range(3):  # por si el salto abarca mas de un periodo
        with cursor() as cur:
            hecho = suscripciones.procesar_una(cur, org_id, ahora())
        hechos.append(hecho)
        if hecho in ("nada", "suspendida"):
            break
    with cursor() as cur:
        s = suscripciones.vista(cur, org_id, ahora())
    return jsonify({"ok": True, "hechos": hechos, "suscripcion": s,
                    "mensaje": f"Se simularon {dias} días: {', '.join(hechos)}."}), 200
