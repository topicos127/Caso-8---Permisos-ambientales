"""Planes y cobro SIMULADO: estados por fechas, cuentas del cobro, tarjeta de prueba y limites. Sin base de datos."""
import re
import unittest
from datetime import date, datetime, timedelta

from permisos import pasarela, planes, suscripciones
from permisos.errores import ApiError

AHORA = datetime(2026, 6, 15, 10, 0, 0)
GB = planes.GB


def sub(estado="activa", fin=None, **extra):
    fila = {"estado": estado, "periodo_inicio": AHORA - timedelta(days=10),
            "periodo_fin": fin if fin is not None else AHORA + timedelta(days=20), "plan": "profesional",
            "ciclo": "mensual"}
    fila.update(extra)
    return fila


class EstadoPorFechas(unittest.TestCase):
    """El solo lectura sale de las fechas: no depende de que el cobro automatico haya corrido."""

    def test_la_prueba_dura_14_dias_y_despues_es_solo_lectura(self):
        s = sub("prueba", AHORA + timedelta(days=planes.DIAS_PRUEBA))
        estado, solo, dias = planes.estado_efectivo(s, AHORA)
        self.assertEqual((estado, solo, dias), ("prueba", False, 14))
        estado, solo, _ = planes.estado_efectivo(s, AHORA + timedelta(days=15))
        self.assertEqual((estado, solo), ("suspendida", True))

    def test_activa_dentro_del_periodo_y_con_el_cobro_pendiente(self):
        self.assertEqual(planes.estado_efectivo(sub("activa"), AHORA)[:2], ("activa", False))
        # Ya paso el fin pero aun no corrio el cobro: no se bloquea a nadie por eso.
        vencida = sub("activa", AHORA - timedelta(hours=2))
        self.assertEqual(planes.estado_efectivo(vencida, AHORA)[:2], ("activa", False))

    def test_la_gracia_dura_3_dias_y_despues_solo_lectura(self):
        s = sub("gracia", AHORA - timedelta(days=1))
        estado, solo, dias = planes.estado_efectivo(s, AHORA)
        self.assertEqual((estado, solo), ("gracia", False))
        self.assertEqual(dias, 3)  # quedan dos dias y fracciones: se muestra 3 (el dia en curso cuenta)
        s = sub("gracia", AHORA - timedelta(days=planes.DIAS_GRACIA, seconds=1))
        self.assertEqual(planes.estado_efectivo(s, AHORA)[:2], ("suspendida", True))

    def test_sin_el_planificador_una_activa_muy_vencida_tambien_queda_en_solo_lectura(self):
        s = sub("activa", AHORA - timedelta(days=10))
        self.assertEqual(planes.estado_efectivo(s, AHORA)[:2], ("suspendida", True))

    def test_cancelada_sigue_vigente_hasta_el_fin_del_periodo_pagado(self):
        self.assertEqual(planes.estado_efectivo(sub("cancelada"), AHORA)[:2], ("cancelada", False))
        pasada = sub("cancelada", AHORA - timedelta(minutes=1))
        self.assertEqual(planes.estado_efectivo(pasada, AHORA)[:2], ("suspendida", True))

    def test_la_cortesia_nunca_se_bloquea(self):
        s = sub("cortesia", suscripciones.FIN_CORTESIA)
        self.assertEqual(planes.estado_efectivo(s, AHORA + timedelta(days=4000))[:2], ("cortesia", False))

    def test_suspendida_es_solo_lectura(self):
        self.assertTrue(planes.estado_efectivo(sub("suspendida"), AHORA)[1])


class Precios(unittest.TestCase):

    def test_precios_acordados(self):
        self.assertEqual([planes.PLANES[c]["centavos_mes"] for c in planes.ORDEN], [4900, 9900, 19900])

    def test_el_anual_cuesta_diez_meses(self):
        for c in planes.ORDEN:
            self.assertEqual(planes.centavos_ciclo(c, "anual"), 10 * planes.centavos_ciclo(c, "mensual"))
        self.assertEqual(planes.centavos_ciclo("profesional", "anual"), 99000)

    def test_limites_acordados(self):
        self.assertEqual(planes.limites("inicio"), {"personas": 3, "expedientes_activos": 15, "almacenamiento": 5 * GB})
        self.assertEqual(planes.limites("profesional"), {"personas": 10, "expedientes_activos": 60,
                                                         "almacenamiento": 25 * GB})
        self.assertEqual(planes.limites("empresa"), {"personas": 25, "expedientes_activos": None,
                                                     "almacenamiento": 100 * GB})

    def test_los_extras_van_subiendo(self):
        self.assertFalse(planes.tiene("inicio", "exportacion"))
        self.assertTrue(planes.tiene("profesional", "exportacion"))
        self.assertTrue(planes.tiene("profesional", "politica_2fa"))
        self.assertFalse(planes.tiene("profesional", "soporte_prioritario"))
        self.assertTrue(planes.tiene("empresa", "soporte_prioritario"))

    def test_dinero_en_texto(self):
        self.assertEqual(planes.dinero(4900), "US$ 49.00")
        self.assertEqual(planes.dinero(199000), "US$ 1,990.00")


class CuentasDelCobro(unittest.TestCase):

    def test_sin_cupon_suma_el_itbms(self):
        c = suscripciones._cargo("inicio", "mensual", 0, 0, 0)
        self.assertEqual((c["subtotal"], c["descuento"], c["itbms"], c["total"]), (4900, 0, 343, 5243))

    def test_cupon_mensual_20_por_ciento(self):
        c = suscripciones._cargo("inicio", "mensual", 20, 12, 0)
        self.assertEqual((c["descuento"], c["itbms"], c["total"], c["meses_cupon"]), (980, 274, 4194, 1))

    def test_cupon_en_un_anual_gasta_los_doce_meses(self):
        c = suscripciones._cargo("inicio", "anual", 20, 12, 0)
        self.assertEqual((c["subtotal"], c["descuento"], c["meses_cupon"]), (49000, 9800, 12))

    def test_cupon_con_pocos_meses_en_un_anual_descuenta_solo_esos_meses(self):
        c = suscripciones._cargo("inicio", "anual", 20, 3, 0)
        self.assertEqual((c["descuento"], c["meses_cupon"]), (int(round(49000 * 0.2 * 3 / 12)), 3))

    def test_sin_meses_de_cupon_no_hay_descuento(self):
        self.assertEqual(suscripciones._cargo("inicio", "mensual", 20, 0, 0)["descuento"], 0)

    def test_el_credito_nunca_deja_un_total_negativo(self):
        c = suscripciones._cargo("inicio", "mensual", 0, 0, 999999)
        self.assertEqual((c["descuento"], c["itbms"], c["total"]), (4900, 0, 0))

    def test_el_credito_del_plan_anterior_se_descuenta(self):
        c = suscripciones._cargo("profesional", "mensual", 0, 0, 4000)
        self.assertEqual((c["descuento"], c["total"]), (4000, 5900 + planes.impuesto(5900)))

    def test_credito_proporcional_al_tiempo_que_queda(self):
        s = sub("activa", plan="inicio", periodo_inicio=AHORA - timedelta(days=15), periodo_fin=AHORA + timedelta(days=15))
        self.assertEqual(suscripciones._credito(s, AHORA), 2450)
        self.assertEqual(suscripciones._credito(sub("prueba"), AHORA), 0)  # la prueba no se pago: no hay credito
        s_vencida = sub("activa", plan="inicio", periodo_fin=AHORA - timedelta(days=1))
        self.assertEqual(suscripciones._credito(s_vencida, AHORA), 0)

    def test_que_es_subir_de_plan(self):
        s = sub("activa", plan="profesional", ciclo="mensual")
        self.assertTrue(suscripciones._es_subida(s, "empresa", "mensual"))
        self.assertTrue(suscripciones._es_subida(s, "profesional", "anual"))
        self.assertFalse(suscripciones._es_subida(s, "inicio", "mensual"))
        self.assertFalse(suscripciones._es_subida(sub("activa", plan="profesional", ciclo="anual"), "profesional", "mensual"))


class PlanQueCabe(unittest.TestCase):
    USO = {"personas": 4, "equipo": 4, "invitaciones": 0, "expedientes_activos": 20, "almacenamiento": 6 * GB}

    def test_inicio_no_cabe_con_ese_uso(self):
        problemas = suscripciones.cabe_en(self.USO, "inicio")
        self.assertEqual(len(problemas), 3)
        self.assertTrue(any("personas" in p for p in problemas))
        self.assertTrue(any("expedientes activos" in p for p in problemas))
        self.assertTrue(any("GB" in p for p in problemas))

    def test_profesional_y_empresa_si_caben(self):
        self.assertEqual(suscripciones.cabe_en(self.USO, "profesional"), [])
        self.assertEqual(suscripciones.cabe_en(self.USO, "empresa"), [])

    def test_empresa_no_tiene_tope_de_expedientes(self):
        self.assertEqual(suscripciones.cabe_en(dict(self.USO, expedientes_activos=10 ** 6), "empresa"), [])


class FalsoCursor:
    """Cursor que responde en orden: suscripcion y despues los conteos de uso."""

    def __init__(self, plan, equipo=0, invitaciones=0, activos=0, bytes_usados=0):
        self.respuestas = [{"plan": plan, "estado": "activa"}, {"n": equipo}, {"n": invitaciones}, {"n": activos},
                           {"b": bytes_usados}]

    def execute(self, *_):
        pass

    def fetchone(self):
        return self.respuestas.pop(0)


class LimitesBlandos(unittest.TestCase):

    def setUp(self):
        from permisos.bd import _esquema
        self._esquema, self._antes = _esquema, _esquema["planes"]
        _esquema["planes"] = True

    def tearDown(self):
        self._esquema["planes"] = self._antes

    def test_frena_crear_el_expediente_16_del_plan_inicio(self):
        with self.assertRaises(ApiError) as e:
            suscripciones.exigir_cupo(FalsoCursor("inicio", activos=15), 1, "expedientes_activos", AHORA)
        self.assertEqual(e.exception.status, 402)
        self.assertEqual(e.exception.extra["plan_limite"], "expedientes_activos")
        self.assertIn("15 expedientes activos", e.exception.mensaje)

    def test_deja_crear_mientras_haya_cupo(self):
        suscripciones.exigir_cupo(FalsoCursor("inicio", activos=14), 1, "expedientes_activos", AHORA)

    def test_frena_la_persona_numero_4_contando_invitaciones_pendientes(self):
        with self.assertRaises(ApiError) as e:
            suscripciones.exigir_cupo(FalsoCursor("inicio", equipo=2, invitaciones=1), 1, "personas", AHORA)
        self.assertIn("hasta 3 personas", e.exception.mensaje)

    def test_frena_un_archivo_que_pasa_el_almacenamiento(self):
        with self.assertRaises(ApiError) as e:
            suscripciones.exigir_cupo(FalsoCursor("inicio", bytes_usados=5 * GB - 100), 1, "almacenamiento", AHORA,
                                      bytes_nuevos=200)
        self.assertEqual(e.exception.status, 402)
        suscripciones.exigir_cupo(FalsoCursor("inicio", bytes_usados=5 * GB - 300), 1, "almacenamiento", AHORA,
                                  bytes_nuevos=200)

    def test_el_mensaje_dice_que_lo_cargado_sigue_disponible(self):
        with self.assertRaises(ApiError) as e:
            suscripciones.exigir_cupo(FalsoCursor("inicio", equipo=3), 1, "personas", AHORA)
        self.assertIn("sigue disponible", e.exception.mensaje)

    def test_empresa_no_frena_expedientes(self):
        class SoloSuscripcion:
            def execute(self, *_):
                pass

            def fetchone(self):
                return {"plan": "empresa", "estado": "activa"}
        suscripciones.exigir_cupo(SoloSuscripcion(), 1, "expedientes_activos", AHORA)

    def test_sin_empresa_o_sin_la_tabla_no_limita_nada(self):
        suscripciones.exigir_cupo(None, None, "personas", AHORA)
        self._esquema["planes"] = False
        suscripciones.exigir_cupo(None, 1, "personas", AHORA)


class Extras(unittest.TestCase):

    def setUp(self):
        from permisos.bd import _esquema
        self._esquema, self._antes = _esquema, _esquema["planes"]
        _esquema["planes"] = True

    def tearDown(self):
        self._esquema["planes"] = self._antes

    class Cursor:
        def __init__(self, fila):
            self.fila = fila

        def execute(self, *_):
            pass

        def fetchone(self):
            return self.fila

    def fila(self, plan, estado="activa", fin=None):
        return {"plan": plan, "estado": estado, "periodo_fin": fin or AHORA + timedelta(days=10),
                "periodo_inicio": AHORA - timedelta(days=5)}

    def test_inicio_no_trae_exportacion_y_el_mensaje_dice_desde_que_plan(self):
        with self.assertRaises(ApiError) as e:
            suscripciones.exigir_extra(self.Cursor(self.fila("inicio")), 1, "exportacion", AHORA)
        self.assertEqual(e.exception.status, 402)
        self.assertEqual(e.exception.extra["plan_extra"], "exportacion")
        self.assertIn("desde el plan Profesional", e.exception.mensaje)

    def test_profesional_empresa_y_cortesia_si_la_traen(self):
        for fila in (self.fila("profesional"), self.fila("empresa"), self.fila("inicio", "cortesia")):
            suscripciones.exigir_extra(self.Cursor(fila), 1, "exportacion", AHORA)
            suscripciones.exigir_extra(self.Cursor(fila), 1, "politica_2fa", AHORA)

    def test_soporte_prioritario_es_solo_de_empresa(self):
        with self.assertRaises(ApiError) as e:
            suscripciones.exigir_extra(self.Cursor(self.fila("profesional")), 1, "soporte_prioritario", AHORA)
        self.assertIn("desde el plan Empresa", e.exception.mensaje)

    def test_sin_plan_al_dia_los_datos_se_pueden_bajar_siempre(self):
        suspendida = self.fila("inicio", "suspendida")
        suscripciones.exigir_extra(self.Cursor(suspendida), 1, "exportacion", AHORA, siempre_sin_plan=True)
        cancelada = self.fila("inicio", "cancelada")
        suscripciones.exigir_extra(self.Cursor(cancelada), 1, "exportacion", AHORA, siempre_sin_plan=True)
        with self.assertRaises(ApiError):  # pero la politica de dos pasos no se abre por eso
            suscripciones.exigir_extra(self.Cursor(suspendida), 1, "politica_2fa", AHORA)


class Pasarela(unittest.TestCase):
    HOY = date(2026, 6, 15)

    def test_las_tarjetas_de_prueba_pasan_luhn(self):
        for n in ("4242424242424242", "5555555555554444", "4000000000000002", "4000000000009995"):
            pasarela.registrar_tarjeta(n, 12, 2030, "123", self.HOY)

    def test_numero_con_un_digito_cambiado_no_pasa(self):
        with self.assertRaises(pasarela.TarjetaInvalida):
            pasarela.registrar_tarjeta("4242424242424241", 12, 2030, "123", self.HOY)

    def test_acepta_espacios_y_guiones(self):
        t = pasarela.registrar_tarjeta("4242 4242-4242 4242", 12, 2030, "123", self.HOY)
        self.assertEqual(t["ultimos4"], "4242")

    def test_vencimiento_y_cvc(self):
        for args in ((5, 2026, "123"), (13, 2030, "123"), (12, 2030, "12"), (12, 2030, "abcd"), (12, 2060, "123")):
            with self.subTest(args=args), self.assertRaises(pasarela.TarjetaInvalida):
                pasarela.registrar_tarjeta("4242424242424242", *args, self.HOY)
        pasarela.registrar_tarjeta("4242424242424242", 6, 2026, "123", self.HOY)  # este mes aun vale
        pasarela.registrar_tarjeta("4242424242424242", 12, 30, "1234", self.HOY)  # año de dos digitos

    def test_lo_que_se_guarda_no_contiene_el_numero_y_no_trae_el_cvc(self):
        t = pasarela.registrar_tarjeta("4242424242424242", 12, 2030, "987", self.HOY)
        for valor in map(str, t.values()):
            self.assertNotIn("4242424242424242", valor)
        # El CVC no es un campo del resultado: es lo unico que garantiza que no se guarda. (No se busca "987" dentro
        # del token porque es aleatorio y esa cadena puede salir por azar.)
        self.assertEqual(sorted(t), ["anio", "marca", "mes", "token", "ultimos4"])
        self.assertEqual(t["ultimos4"], "4242")

    def test_cobro_aprobado_rechazado_y_sin_fondos(self):
        ok = pasarela.registrar_tarjeta("4242424242424242", 12, 2030, "123", self.HOY)["token"]
        no = pasarela.registrar_tarjeta("4000000000000002", 12, 2030, "123", self.HOY)["token"]
        sin = pasarela.registrar_tarjeta("4000000000009995", 12, 2030, "123", self.HOY)["token"]
        self.assertTrue(pasarela.cobrar(ok, 5000)["aprobado"])
        self.assertEqual(pasarela.cobrar(no, 5000)["codigo"], "tarjeta_rechazada")
        r = pasarela.cobrar(sin, 5000)
        self.assertFalse(r["aprobado"])
        self.assertEqual(r["codigo"], "fondos_insuficientes")
        self.assertIn("fondos", r["mensaje"])

    def test_sin_tarjeta_no_se_cobra_y_cobrar_cero_siempre_pasa(self):
        self.assertEqual(pasarela.cobrar(None, 5000)["codigo"], "sin_tarjeta")
        self.assertEqual(pasarela.cobrar("tok_inventado", 5000)["codigo"], "sin_tarjeta")
        self.assertTrue(pasarela.cobrar(None, 0)["aprobado"])

    def test_marcas(self):
        self.assertEqual(pasarela.marca_de("4242424242424242"), "visa")
        self.assertEqual(pasarela.marca_de("5555555555554444"), "mastercard")
        self.assertEqual(pasarela.marca_de("378282246310005"), "amex")


class IngresoMensual(unittest.TestCase):

    def test_mensual_a_precio_de_lista(self):
        s = sub("activa", plan="profesional", ciclo="mensual", cupon_meses=0, cupon_porcentaje=0)
        self.assertEqual(suscripciones._mensual_neto(s), 9900)

    def test_anual_se_reparte_en_doce_meses(self):
        s = sub("activa", plan="profesional", ciclo="anual", cupon_meses=0, cupon_porcentaje=0)
        self.assertEqual(suscripciones._mensual_neto(s), 8250)

    def test_el_cupon_vigente_baja_el_aporte_y_uno_gastado_no(self):
        con = sub("activa", plan="inicio", ciclo="mensual", cupon_meses=5, cupon_porcentaje=20)
        self.assertEqual(suscripciones._mensual_neto(con), 3920)
        gastado = sub("activa", plan="inicio", ciclo="mensual", cupon_meses=0, cupon_porcentaje=20)
        self.assertEqual(suscripciones._mensual_neto(gastado), 4900)


class CuponesDeLaAdministracion(unittest.TestCase):

    class Cursor:
        def __init__(self):
            self.sql = []

        def execute(self, sql, params=()):
            self.sql.append((sql, params))

    def validos(self, **cambios):
        datos = {"codigo": "bienvenida15", "porcentaje": 15, "meses": 3, "usos_max": 10}
        datos.update(cambios)
        return datos

    def test_crea_con_el_codigo_en_mayusculas(self):
        cur = self.Cursor()
        self.assertEqual(suscripciones.crear_cupon(cur, self.validos(), AHORA), "BIENVENIDA15")
        self.assertEqual(cur.sql[0][1][:4], ("BIENVENIDA15", 15, 3, 10))

    def test_rechaza_datos_invalidos(self):
        for malo in ({"codigo": "ab"}, {"codigo": "con espacio"}, {"codigo": "ñandú"}, {"porcentaje": 0},
                     {"porcentaje": 101}, {"porcentaje": True}, {"meses": 0}, {"meses": 37}, {"usos_max": 0},
                     {"usos_max": "5"}, {"vence": "manana"}):
            with self.subTest(malo=malo), self.assertRaises(ApiError) as e:
                suscripciones.crear_cupon(self.Cursor(), self.validos(**malo), AHORA)
            self.assertEqual(e.exception.status, 400)

    def test_acepta_fecha_de_vencimiento(self):
        cur = self.Cursor()
        suscripciones.crear_cupon(cur, self.validos(vence="2027-01-31"), AHORA)
        self.assertEqual(cur.sql[0][1][4], datetime(2027, 1, 31, 23, 59, 59))


class PaginaPublicaCoincideConLaPlataforma(unittest.TestCase):
    """Los precios y limites del sitio publico salen de escribirlos a mano: esta prueba evita que se desfasen
    del catalogo que usa la plataforma."""

    @staticmethod
    def leer(nombre):
        import os
        raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(raiz, "static", nombre), encoding="utf-8") as f:
            return f.read()

    def test_los_precios_de_las_tarjetas(self):
        for pagina in ("planes.html", "index.html"):
            html = self.leer(pagina)
            for clave in planes.ORDEN:
                m = re.search(rf'data-plan="{clave}" data-precio="(\d+)"><b>US\$ (\d+)</b>', html)
                with self.subTest(pagina=pagina, plan=clave):
                    self.assertIsNotNone(m, "no se encontro la tarjeta del plan")
                    esperado = planes.PLANES[clave]["centavos_mes"] // 100
                    self.assertEqual((int(m.group(1)), int(m.group(2))), (esperado, esperado))

    def test_el_anual_de_la_pagina_es_el_de_la_plataforma(self):
        js = self.leer("js/pag-planes.js")
        self.assertIn("mensual * 10", js)
        self.assertEqual(planes.MESES_ANUAL_PAGADOS, 10)

    def test_la_tabla_comparativa_tiene_los_limites_del_catalogo(self):
        html = self.leer("planes.html")
        fila = lambda nombre: re.search(rf"<th scope=\"row\">{nombre}</th><td>(.*?)</td><td>(.*?)</td><td>(.*?)</td>", html)  # noqa: E731
        personas = fila("Personas en el equipo")
        expedientes = fila("Expedientes activos")
        docs = fila("Documentos")
        for i, clave in enumerate(planes.ORDEN):
            lim = planes.limites(clave)
            with self.subTest(plan=clave):
                self.assertTrue(personas.group(i + 1).startswith(str(lim["personas"])))
                if lim["expedientes_activos"] is None:
                    self.assertIn("Sin límite", expedientes.group(i + 1))
                else:
                    self.assertEqual(expedientes.group(i + 1), str(lim["expedientes_activos"]))
                self.assertEqual(docs.group(i + 1), f"{lim['almacenamiento'] // planes.GB} GB")

    def test_la_tabla_comparativa_dice_que_plan_trae_cada_extra(self):
        html = self.leer("planes.html")
        for extra, texto in (("exportacion", "Exportación de todos los datos"),
                             ("politica_2fa", "Dos pasos obligatorios para el equipo")):
            m = re.search(rf"<th scope=\"row\">{texto}</th><td>(.*?)</td><td>(.*?)</td><td>(.*?)</td>", html)
            for i, clave in enumerate(planes.ORDEN):
                with self.subTest(extra=extra, plan=clave):
                    self.assertEqual(m.group(i + 1) == "Sí", planes.tiene(clave, extra))

    def test_el_cupon_de_lanzamiento_se_describe_como_es(self):
        html = self.leer("planes.html")
        c = suscripciones.CUPON_DE_LANZAMIENTO
        self.assertIn(c["codigo"], html)
        self.assertIn(f"{c['porcentaje']} %", html)
        self.assertIn(f"{c['meses']} meses", html)
        self.assertIn(f"primeras {c['usos_max']}", html)

    def test_los_dias_de_prueba_son_los_que_dice_el_sitio(self):
        html = self.leer("planes.html")
        self.assertIn(f"prueba de {planes.DIAS_PRUEBA} días", html)


class Catalogo(unittest.TestCase):

    def test_el_catalogo_publico_no_lleva_nada_de_ninguna_empresa(self):
        cat = planes.catalogo_publico()
        self.assertEqual([p["clave"] for p in cat], ["inicio", "profesional", "empresa"])
        self.assertEqual(cat[1]["centavos_anual"], 99000)
        self.assertEqual(cat[2]["expedientes_activos"], None)

    def test_el_cupon_de_lanzamiento(self):
        c = suscripciones.CUPON_DE_LANZAMIENTO
        self.assertEqual((c["codigo"], c["porcentaje"], c["meses"], c["usos_max"]), ("LANZAMIENTO20", 20, 12, 5))


if __name__ == "__main__":
    unittest.main()
