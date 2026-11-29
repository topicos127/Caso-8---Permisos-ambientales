"""Apto es una herramienta privada para consultoras: no habla por MiAmbiente ni presenta como ley lo que es una guia.
Plazos de referencia (configurables), aviso de independencia, «Consulta de estado» y listas sugeridas."""
import glob
import os
import re
import unittest

from permisos import config, reglas

STATIC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static")
PUBLICAS = ["index", "producto", "planes", "seguridad", "consultar", "preguntas"]


def leer(nombre):
    with open(os.path.join(STATIC, nombre), encoding="utf-8") as f:
        return f.read()


def paginas_y_scripts():
    archivos = glob.glob(os.path.join(STATIC, "*.html")) + glob.glob(os.path.join(STATIC, "js", "pag-*.js"))
    return archivos + [os.path.join(STATIC, "js", "api.js")]


class PlazosDeReferencia(unittest.TestCase):
    DEFECTO = {"I": 20, "II": 40, "III": 80}

    def test_sin_variable_se_usan_los_de_siempre(self):
        self.assertEqual(config.leer_plazos(None, self.DEFECTO), self.DEFECTO)
        self.assertEqual(config.leer_plazos("", self.DEFECTO), self.DEFECTO)
        self.assertEqual(config.PLAZOS_REFERENCIA, self.DEFECTO)

    def test_se_pueden_ajustar_sin_tocar_el_codigo(self):
        self.assertEqual(config.leer_plazos("I=10, ii=30 ,III=60", self.DEFECTO), {"I": 10, "II": 30, "III": 60})

    def test_un_valor_mal_escrito_impide_arrancar(self):
        for malo in ("I=0,II=40,III=80", "I=20,II=40", "I=20,II=40,III=80,IV=5", "I=veinte,II=40,III=80",
                     "I=20,II=40,III=366", "20,40,80", "I=20;II=40;III=80"):
            with self.subTest(valor=malo), self.assertRaises(ValueError):
                config.leer_plazos(malo, self.DEFECTO)

    def test_el_semaforo_usa_los_plazos_de_referencia(self):
        exp = {"codigo": "X-1", "categoria": "I", "estado": "pendiente", "fecha_ingreso": "2026-01-05", "fecha_sometimiento": None}
        r = reglas.calcular_semaforo(exp, dia=reglas.como_fecha("2026-01-10"))
        self.assertEqual(r["limite_dias"], config.PLAZOS_REFERENCIA["I"])
        self.assertIn("plazo de referencia", r["alerta_vencimiento"])

    def test_el_sitio_muestra_los_mismos_numeros_que_la_configuracion(self):
        p = config.PLAZOS_REFERENCIA
        self.assertIn(f"{p['I']} · {p['II']} · {p['III']} días", leer("index.html"))

    def test_ninguna_pantalla_presenta_los_plazos_como_ley(self):
        for archivo in paginas_y_scripts():
            with open(archivo, encoding="utf-8") as f:
                texto = f.read()
            with self.subTest(archivo=os.path.basename(archivo)):
                self.assertNotRegex(texto, r"(?i)plazos? legales?")
                self.assertNotIn("Ley 41", texto)
        self.assertIn("Apto no es una fuente oficial", leer("expediente-detalle.html"))


class IndependenciaDeLaInstitucion(unittest.TestCase):

    def test_el_aviso_esta_donde_una_persona_lo_ve(self):
        for pagina in PUBLICAS + ["login", "terminos", "privacidad"]:
            with self.subTest(pagina=pagina):
                self.assertRegex(leer(pagina + ".html"), r"(?i)no está afiliada")

    def test_los_terminos_dicen_que_no_reemplaza_los_sistemas_oficiales(self):
        t = leer("terminos.html")
        self.assertIn("Independencia", t)
        self.assertIn("no reemplaza los sistemas oficiales", t)


class ConsultaDeEstado(unittest.TestCase):

    def test_ya_no_se_llama_consulta_publica(self):
        for archivo in paginas_y_scripts():
            with open(archivo, encoding="utf-8") as f:
                texto = f.read()
            with self.subTest(archivo=os.path.basename(archivo)):
                self.assertNotRegex(texto, r"(?i)consulta p[uú]blica")

    def test_el_menu_y_la_pagina_usan_el_nombre_nuevo(self):
        self.assertIn("texto: 'Consulta de estado'", leer(os.path.join("js", "api.js")))
        self.assertIn("<title>Consulta de estado — Apto</title>", leer("consulta-publica.html"))

    def test_la_direccion_de_la_pagina_no_cambia(self):
        self.assertTrue(os.path.isfile(os.path.join(STATIC, "consulta-publica.html")))


class ListasSugeridas(unittest.TestCase):

    def test_la_lista_de_documentos_se_presenta_como_sugerida(self):
        self.assertRegex(leer("expediente-nuevo.html"), r"lista sugerida de documentos")
        self.assertRegex(leer("expediente-nuevo.html"), r"Apto no reemplaza el reglamento")
        self.assertRegex(leer("expediente-detalle.html"), r"Lista sugerida según la categoría")


if __name__ == "__main__":
    unittest.main()
