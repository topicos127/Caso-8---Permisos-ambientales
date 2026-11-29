"""Las tipografias se sirven desde la propia aplicacion: ninguna pagina pide nada a Google y la politica de contenido
ya no lo permite."""
import glob
import os
import re
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATIC = os.path.join(RAIZ, "static")


class TipografiasPropias(unittest.TestCase):

    def test_ninguna_pagina_pide_fuentes_a_google(self):
        paginas = glob.glob(os.path.join(STATIC, "*.html"))
        self.assertGreater(len(paginas), 20)
        for pagina in paginas:
            with open(pagina, encoding="utf-8") as f:
                html = f.read()
            with self.subTest(pagina=os.path.basename(pagina)):
                self.assertNotIn("googleapis", html)
                self.assertNotIn("gstatic", html)

    def test_cada_font_face_apunta_a_un_archivo_que_existe(self):
        with open(os.path.join(STATIC, "css", "estilos.css"), encoding="utf-8") as f:
            css = f.read()
        reglas = re.findall(r"@font-face \{[^}]*url\('\.\./fonts/([^']+)'\)", css)
        self.assertEqual(sorted(reglas), ["Inter.woff2", "JetBrainsMono.woff2", "PlusJakartaSans.woff2"])
        for archivo in reglas:
            ruta = os.path.join(STATIC, "fonts", archivo)
            with self.subTest(archivo=archivo):
                self.assertTrue(os.path.isfile(ruta))
                with open(ruta, "rb") as f:
                    self.assertEqual(f.read(4), b"wOF2", "no es un woff2 valido")

    def test_las_tres_familias_del_diseno_estan_declaradas(self):
        with open(os.path.join(STATIC, "css", "estilos.css"), encoding="utf-8") as f:
            css = f.read()
        for familia in ("Inter", "Plus Jakarta Sans", "JetBrains Mono"):
            self.assertRegex(css, rf"@font-face \{{ font-family: '{familia}'")

    def test_la_licencia_viaja_con_las_fuentes(self):
        with open(os.path.join(STATIC, "fonts", "LICENCIAS.txt"), encoding="utf-8") as f:
            texto = f.read()
        self.assertIn("SIL Open Font License", texto)

    def test_la_politica_de_contenido_ya_no_nombra_a_google(self):
        from permisos.errores import CSP
        self.assertNotIn("google", CSP)
        self.assertNotIn("gstatic", CSP)
        self.assertIn("font-src 'self';", CSP)
        self.assertIn("script-src 'self';", CSP)

    def test_el_servidor_entrega_las_fuentes_con_su_tipo(self):
        from permisos import bd, create_app
        # create_app prepara la base si hay una al alcance y deja marcadas las banderas del esquema: se restauran
        # para no alterar a las pruebas que siguen (que simulan la base).
        esquema, columnas, estado = dict(bd._esquema), set(bd._columnas_ok), dict(bd._estado_bd)
        try:
            cliente = create_app().test_client()
            r = cliente.get("/fonts/Inter.woff2")
        finally:
            bd._esquema.update(esquema)
            bd._columnas_ok.clear()
            bd._columnas_ok.update(columnas)
            bd._estado_bd.update(estado)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.mimetype, "font/woff2")
        self.assertEqual(r.data[:4], b"wOF2")


if __name__ == "__main__":
    unittest.main()
