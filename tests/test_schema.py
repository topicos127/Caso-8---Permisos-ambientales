"""schema.sql lo aplica scripts/init_db.py (el Pre-Deploy de Railway) separando por ";": cada sentencia debe quedar entera."""
import os
import re
import sys
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "scripts"))

import init_db  # noqa: E402


def leer():
    with open(os.path.join(RAIZ, "schema.sql"), encoding="utf-8") as f:
        return f.read()


class SchemaParaElPreDeploy(unittest.TestCase):

    def test_cada_sentencia_queda_entera(self):
        sentencias = list(init_db.sentencias(leer()))
        self.assertGreater(len(sentencias), 10)
        for s in sentencias:
            with self.subTest(sentencia=s[:60]):
                self.assertEqual(s.count("("), s.count(")"), "parentesis sin cerrar: la sentencia quedo partida")
                self.assertRegex(s, r"^(CREATE TABLE IF NOT EXISTS|ALTER TABLE|CREATE INDEX|INSERT)")

    def test_toda_tabla_creada_esta_completa(self):
        creadas = re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)", leer())
        separadas = [re.match(r"CREATE TABLE IF NOT EXISTS (\w+)", s).group(1)
                     for s in init_db.sentencias(leer()) if s.startswith("CREATE TABLE")]
        self.assertEqual(creadas, separadas)

    def test_un_punto_y_coma_en_un_comentario_de_linea_no_parte_nada(self):
        sql = "CREATE TABLE IF NOT EXISTS t (\n  a INT,  -- uno; dos\n  b INT\n);\n"
        self.assertEqual(len(list(init_db.sentencias(sql))), 1)

    def test_incluye_las_tablas_de_planes(self):
        nombres = re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)", leer())
        for t in ("suscripciones", "facturas", "cupones", "cupon_canjes"):
            self.assertIn(t, nombres)


if __name__ == "__main__":
    unittest.main()
