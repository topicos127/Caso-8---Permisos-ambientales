"""Suscripciones y cupones vistos por la administracion de la plataforma (cobro SIMULADO).

Solo el administrador. Ve planes, estados, cifras agregadas y uso de cada consultora; nunca el contenido de sus
expedientes. Los ajustes no cobran nada: sirven para dar cortesias, extender pruebas o corregir un plan.
"""
from flask import Blueprint, g, jsonify, request

from .. import suscripciones
from ..bd import _esquema, cursor
from ..errores import ApiError
from ..reglas import ahora
from ..seguridad import requiere_admin

bp = Blueprint("cobros", __name__)


def _con_planes():
    if not _esquema["planes"]:
        raise ApiError(503, "Los planes aún no están disponibles: falta actualizar la base de datos.")


@bp.route("/plataforma/suscripciones", methods=["GET"])
@requiere_admin
def tablero():
    _con_planes()
    with cursor() as cur:
        return jsonify(suscripciones.panel(cur, ahora())), 200


@bp.route("/plataforma/suscripciones/<int:org_id>/ajustar", methods=["POST"])
@requiere_admin
def ajustar(org_id):
    _con_planes()
    data = request.get_json(silent=True) or {}
    with cursor() as cur:
        texto = suscripciones.ajustar(cur, org_id, data.get("accion"), data, ahora(), g.usuario["id"])
    return jsonify({"ok": True, "mensaje": texto[0].upper() + texto[1:] + "."}), 200


@bp.route("/plataforma/cupones", methods=["GET"])
@requiere_admin
def cupones():
    _con_planes()
    with cursor() as cur:
        return jsonify({"cupones": suscripciones.listar_cupones(cur)}), 200


@bp.route("/plataforma/cupones", methods=["POST"])
@requiere_admin
def nuevo_cupon():
    _con_planes()
    with cursor() as cur:
        codigo = suscripciones.crear_cupon(cur, request.get_json(silent=True) or {}, ahora())
    return jsonify({"ok": True, "mensaje": f"Cupón {codigo} creado."}), 201


@bp.route("/plataforma/cupones/<int:cupon_id>/activo", methods=["POST"])
@requiere_admin
def activar_cupon(cupon_id):
    _con_planes()
    activo = (request.get_json(silent=True) or {}).get("activo")
    if not isinstance(activo, bool):
        raise ApiError(400, "Indique si el cupón queda activo o no.")
    with cursor() as cur:
        suscripciones.activar_cupon(cur, cupon_id, activo)
    return jsonify({"ok": True, "mensaje": "Cupón activado." if activo else "Cupón desactivado."}), 200
