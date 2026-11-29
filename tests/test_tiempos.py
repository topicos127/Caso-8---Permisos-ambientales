"""«Mis tiempos»: preparacion, respuesta, devoluciones y reentregas, con fechas conocidas. Sin base de datos."""
import unittest
from datetime import date

from permisos import tiempos

HOY = date(2026, 6, 15)


def exp(i, categoria="II", ingreso="2026-06-01", sometido=None, estado="pendiente"):
    return {"id": i, "categoria": categoria, "estado": estado, "fecha_ingreso": ingreso, "fecha_sometimiento": sometido}


def res(resultado, fecha):
    return {"resultado": resultado, "fecha_resolucion": fecha}


class Preparacion(unittest.TestCase):

    def test_promedio_de_dias_de_ingreso_a_sometimiento(self):
        # 10 y 20 dias calendario -> 15
        e = [exp(1, ingreso="2026-05-01", sometido="2026-05-11"), exp(2, ingreso="2026-05-01", sometido="2026-05-21"), exp(3)]
        r = tiempos.calcular(e, {}, {}, [], HOY)["resumen"]
        self.assertEqual(r["preparacion"], {"promedio": 15.0, "n": 2})
        self.assertEqual((r["expedientes"], r["sometidos"]), (3, 2))

    def test_sin_sometidos_no_hay_promedio_y_no_falla(self):
        r = tiempos.calcular([exp(1)], {}, {}, [], HOY)["resumen"]
        self.assertEqual(r["preparacion"], {"promedio": None, "n": 0})
        self.assertIsNone(r["aprobacion_pct"])

    def test_sin_expedientes(self):
        t = tiempos.calcular([], {}, {}, [], HOY)
        self.assertFalse(t["hay_datos"])
        self.assertEqual(t["resumen"]["expedientes"], 0)
        self.assertIsNone(t["resumen"]["documentos"]["pct_reentrega"])
        self.assertEqual(len(t["por_mes"]), 6)

    def test_una_fecha_de_sometimiento_anterior_al_ingreso_no_cuenta(self):
        r = tiempos.calcular([exp(1, ingreso="2026-05-10", sometido="2026-05-01")], {}, {}, [], HOY)["resumen"]
        self.assertEqual(r["preparacion"]["n"], 0)


class Respuesta(unittest.TestCase):

    def test_dias_habiles_entre_sometimiento_y_resolucion(self):
        # lunes 2026-06-01 -> lunes 2026-06-15: 10 dias habiles (sin los fines de semana)
        e = [exp(1, ingreso="2026-05-25", sometido="2026-06-01", estado="aprobado")]
        r = tiempos.calcular(e, {1: res("aprobado", "2026-06-15")}, {}, [], HOY)["resumen"]
        self.assertEqual(r["evaluacion"], {"promedio": 10.0, "n": 1})

    def test_aprobacion_y_resueltos(self):
        e = [exp(1, sometido="2026-06-02", estado="aprobado"), exp(2, sometido="2026-06-02", estado="aprobado"),
             exp(3, sometido="2026-06-02", estado="rechazado"), exp(4, sometido="2026-06-02", estado="evaluacion")]
        rs = {1: res("aprobado", "2026-06-10"), 2: res("aprobado", "2026-06-11"), 3: res("rechazado", "2026-06-12")}
        r = tiempos.calcular(e, rs, {}, [], HOY)["resumen"]
        self.assertEqual((r["resueltos"], r["aprobados"], r["rechazados"]), (3, 2, 1))
        self.assertEqual(r["aprobacion_pct"], 66.7)

    def test_resolucion_anterior_al_sometimiento_no_cuenta_en_el_promedio(self):
        e = [exp(1, sometido="2026-06-10", estado="aprobado")]
        r = tiempos.calcular(e, {1: res("aprobado", "2026-06-01")}, {}, [], HOY)["resumen"]
        self.assertEqual(r["evaluacion"]["n"], 0)
        self.assertEqual(r["resueltos"], 1)


class Retrabajo(unittest.TestCase):

    def test_devoluciones_por_expediente_y_porcentaje_devuelto(self):
        e = [exp(1), exp(2), exp(3), exp(4)]
        r = tiempos.calcular(e, {}, {1: 2, 3: 1}, [], HOY)["resumen"]["devoluciones"]
        self.assertEqual(r, {"total": 3, "por_expediente": 0.75, "expedientes_devueltos": 2, "pct_devueltos": 50.0})

    def test_reentregas_de_documentos(self):
        docs = [{"versiones": 1}, {"versiones": 1}, {"versiones": 3}, {"versiones": 0}]  # 0: archivo anterior a las versiones
        d = tiempos.calcular([exp(1)], {}, {}, docs, HOY)["resumen"]["documentos"]
        self.assertEqual(d["recibidos"], 4)
        self.assertEqual(d["con_reentrega"], 1)
        self.assertEqual(d["pct_reentrega"], 25.0)
        self.assertEqual(d["versiones_por_documento"], 1.5)  # (1 + 1 + 3 + 1) / 4


class Desgloses(unittest.TestCase):

    def test_por_categoria(self):
        e = [exp(1, "I", "2026-05-01", "2026-05-06"), exp(2, "III", "2026-05-01", "2026-05-31"), exp(3, "III", "2026-05-01", "2026-05-11")]
        c = tiempos.calcular(e, {}, {}, [], HOY)["por_categoria"]
        self.assertEqual(c["I"]["preparacion"]["promedio"], 5.0)
        self.assertEqual(c["III"]["preparacion"]["promedio"], 20.0)
        self.assertEqual(c["II"]["expedientes"], 0)
        self.assertIsNone(c["II"]["preparacion"]["promedio"])

    def test_una_categoria_rara_cuenta_como_ii_igual_que_el_semaforo(self):
        c = tiempos.calcular([exp(1, "X")], {}, {}, [], HOY)["por_categoria"]
        self.assertEqual(c["II"]["expedientes"], 1)

    def test_por_mes_cubre_seis_meses_hasta_el_actual(self):
        e = [exp(1, ingreso="2026-06-02", sometido="2026-06-12"), exp(2, ingreso="2026-03-10", sometido="2026-03-20"),
             exp(3, ingreso="2025-12-01", sometido="2025-12-05")]
        meses = tiempos.calcular(e, {}, {}, [], HOY)["por_mes"]
        self.assertEqual([m["mes"] for m in meses], ["2026-01", "2026-02", "2026-03", "2026-04", "2026-05", "2026-06"])
        self.assertEqual(meses[-1]["etiqueta"], "jun 2026")
        self.assertEqual((meses[-1]["ingresados"], meses[-1]["sometidos"], meses[-1]["preparacion"]), (1, 1, 10.0))
        self.assertEqual(meses[2]["preparacion"], 10.0)
        self.assertEqual(sum(m["ingresados"] for m in meses), 2, "diciembre queda fuera de los seis meses")

    def test_la_serie_cruza_el_cambio_de_anio(self):
        meses = tiempos.calcular([], {}, {}, [], date(2026, 2, 10))["por_mes"]
        self.assertEqual([m["mes"] for m in meses], ["2025-09", "2025-10", "2025-11", "2025-12", "2026-01", "2026-02"])

    def test_acepta_fechas_como_texto_o_como_fecha(self):
        e = [exp(1, ingreso=date(2026, 5, 1), sometido=date(2026, 5, 11)), exp(2, ingreso="2026-05-01", sometido="2026-05-11")]
        self.assertEqual(tiempos.calcular(e, {}, {}, [], HOY)["resumen"]["preparacion"]["promedio"], 10.0)


if __name__ == "__main__":
    unittest.main()
