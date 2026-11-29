"""Pruebas de navegador (Playwright): lo que ve y hace una persona, de punta a punta.

Necesitan la aplicacion corriendo con la base sembrada (la misma de las suites de Robot):
    BASE_URL=http://localhost:5000 python -m unittest tests/e2e/test_flujos.py
Variables: BASE_URL (por defecto http://localhost:5000) y E2E_CANAL ("msedge" o "chrome" para usar el navegador instalado;
sin ella se usa el Chromium de Playwright, que es lo que corre el CI).

Cada corrida crea su propia consultora con la API de la administracion, asi que no toca los datos sembrados de las otras
suites. Nada de esto debe correrse contra produccion.
"""
import os
import time
import unittest
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright

BASE = os.environ.get("BASE_URL", "http://localhost:5000").rstrip("/")
HOST = urlparse(BASE).netloc
CANAL = os.environ.get("E2E_CANAL") or None
CLAVE = "Clave12345"
PAGINAS_PUBLICAS = ["index", "producto", "planes", "seguridad", "consultar", "preguntas"]
CABECERA = {"X-Requested-With": "fetch"}


class Observador:
    """Va anotando lo que sale mal en una pagina: errores de consola, peticiones fallidas y llamadas a otros sitios."""

    def __init__(self, pagina):
        self.errores, self.externos, self.fallidas = [], [], []
        pagina.on("pageerror", lambda e: self.errores.append(f"pageerror: {e}"))
        pagina.on("console", lambda m: self.errores.append(f"console: {m.text}") if m.type == "error" and "status of 4" not in m.text else None)
        pagina.on("request", lambda r: self.externos.append(r.url) if urlparse(r.url).netloc not in (HOST, "") and not r.url.startswith(("data:", "blob:")) else None)
        pagina.on("requestfailed", lambda r: self.fallidas.append(r.url))


class FlujosDelNavegador(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.navegador = cls.pw.chromium.launch(channel=CANAL, headless=True)
        cls.admin = cls.pw.request.new_context(base_url=BASE, extra_http_headers=CABECERA)
        r = cls.admin.post("/admin/login", data={"email": "admin@ejemplo.com", "password": "Admin2026*"})
        assert r.ok, f"no se pudo entrar como administrador ({r.status}): {r.text()[:200]}"
        sufijo = str(int(time.time() * 1000))[-8:]
        cls.correo = f"e2e.{sufijo}@ejemplo.com"
        r = cls.admin.post("/plataforma/empresas", data={"nombre": f"E2E Navegador {sufijo}", "email_jefe": cls.correo})
        assert r.ok, r.text()
        cls.org_id = r.json()["id"]
        token = r.json()["enlace"].split("invitacion=")[1]
        anonimo = cls.pw.request.new_context(base_url=BASE, extra_http_headers=CABECERA)
        r = anonimo.post("/registro", data={"nombre": "Directora E2E", "email": cls.correo, "password": CLAVE,
                                              "invitacion": token, "acepto_terminos": True})
        assert r.ok, r.text()

    @classmethod
    def tearDownClass(cls):
        cls.admin.dispose()
        cls.navegador.close()
        cls.pw.stop()

    # ---------------------------------------------------------------- ayudas
    def contexto(self, ancho=1440, alto=900):
        ctx = self.navegador.new_context(viewport={"width": ancho, "height": alto})
        ctx.set_default_timeout(15000)
        self.addCleanup(ctx.close)
        return ctx

    def entrar(self, ctx, correo, clave=CLAVE):
        pg = ctx.new_page()
        obs = Observador(pg)
        pg.goto(BASE + "/login.html")
        pg.fill("#email", correo)
        pg.fill("#password", clave)
        pg.click("#submitBtn")
        pg.wait_for_url(lambda u: "login" not in u)
        pg.evaluate("sessionStorage.setItem('terminos_ok','1'); sessionStorage.setItem('tour_ok','1')")
        return pg, obs

    def simular(self, dias):
        r = self.admin.post(f"/plataforma/suscripciones/{self.org_id}/simular", data={"dias": dias})
        self.assertTrue(r.ok, r.text())

    # ---------------------------------------------------------------- sitio publico y fuentes
    def test_01_el_sitio_publico_carga_sin_errores_ni_llamadas_externas(self):
        ctx = self.contexto()
        pg = ctx.new_page()
        obs = Observador(pg)
        for nombre in PAGINAS_PUBLICAS:
            with self.subTest(pagina=nombre):
                pg.goto(f"{BASE}/{nombre}.html")
                pg.wait_for_load_state("networkidle")
                expect(pg.locator("h1")).to_have_count(1)
                expect(pg.locator("h1")).to_be_visible()
        self.assertEqual(obs.errores, [])
        self.assertEqual(obs.externos, [], "el sitio no debe pedir nada a otros dominios")
        self.assertEqual(obs.fallidas, [])

    def test_02_el_menu_del_sitio_lleva_a_cada_pagina(self):
        pg = self.contexto().new_page()
        pg.goto(BASE + "/index.html")
        for destino in ("planes", "seguridad", "preguntas"):
            pg.locator(f'.l-nav a[href="{destino}.html"]').first.click()
            pg.wait_for_url(f"**/{destino}.html")
            expect(pg.locator('.l-nav a[aria-current="page"]')).to_have_attribute("href", f"{destino}.html")

    def test_03_las_tipografias_salen_de_la_propia_aplicacion(self):
        pg = self.contexto().new_page()
        obs = Observador(pg)
        archivos = []
        pg.on("response", lambda r: archivos.append((r.url, r.status)) if "/fonts/" in r.url else None)
        pg.goto(BASE + "/login.html")
        pg.wait_for_load_state("networkidle")
        pg.evaluate("document.fonts.ready")
        self.assertTrue(pg.evaluate("document.fonts.check('16px Inter')"))
        self.assertTrue(pg.evaluate("document.fonts.check('700 16px \"Plus Jakarta Sans\"')"))
        self.assertTrue(archivos, "no se pidio ninguna fuente a /fonts")
        self.assertTrue(all(estado == 200 for _, estado in archivos), archivos)
        self.assertEqual(obs.externos, [])

    # ---------------------------------------------------------------- trabajo diario
    def test_04_entrar_crear_un_expediente_y_verlo_en_la_lista(self):
        pg, obs = self.entrar(self.contexto(), self.correo)
        expect(pg.locator(".content")).to_be_visible()
        pg.goto(BASE + "/expediente-nuevo.html")
        pg.fill("#proyecto", "Planta Solar E2E")
        pg.fill("#promotor", "Energia Verde E2E S.A.")
        pg.click("#btnGuardar")
        expect(pg.locator(".toast.exito")).to_contain_text("creado correctamente")
        pg.wait_for_url("**/expediente-detalle.html?codigo=*")
        expect(pg.locator("body")).to_contain_text("Planta Solar E2E")
        pg.goto(BASE + "/expedientes.html")
        expect(pg.locator("#buscador")).to_be_visible()
        expect(pg.locator("body")).to_contain_text("Planta Solar E2E")
        self.assertEqual(obs.errores, [])
        self.assertEqual(obs.externos, [])

    def test_04b_el_panel_muestra_mis_tiempos_y_el_aviso_de_independencia(self):
        pg, obs = self.entrar(self.contexto(), self.correo)
        pg.goto(BASE + "/dashboard.html")
        expect(pg.locator("#panel-tiempos")).to_be_visible()
        expect(pg.locator("#panel-tiempos h3")).to_have_text("Mis tiempos")
        expect(pg.locator("#tiempos-kpis")).to_contain_text("Preparación")
        expect(pg.locator("#tiempos-kpis")).to_contain_text("Devoluciones internas")
        expect(pg.locator("#tiempos-categorias")).to_contain_text("Categoría II")
        self.assertEqual(obs.errores, [])
        pg.goto(BASE + "/index.html")
        expect(pg.locator(".l-footer")).to_contain_text("no está afiliada a MiAmbiente")

    def test_05_el_menu_en_el_celular_se_abre_y_se_cierra(self):
        pg, _ = self.entrar(self.contexto(390, 844), self.correo)
        pg.goto(BASE + "/dashboard.html")
        boton = pg.locator(".btn-menu")
        expect(boton).to_be_visible()
        expect(pg.locator(".rail")).not_to_be_in_viewport()
        boton.click()
        expect(pg.locator("body")).to_have_class(__import__("re").compile(r"menu-abierto"))
        expect(pg.locator(".rail")).to_be_in_viewport()
        pg.keyboard.press("Escape")
        expect(pg.locator("body")).not_to_have_class(__import__("re").compile(r"menu-abierto"))
        self.assertEqual(pg.evaluate("document.documentElement.scrollWidth - innerWidth"), 0, "no debe haber desborde horizontal")

    # ---------------------------------------------------------------- planes y cobro simulado
    def test_06_suscribirse_con_tarjeta_de_prueba_y_ver_la_factura(self):
        pg, _ = self.entrar(self.contexto(), self.correo)
        pg.goto(BASE + "/empresa.html#plan")
        expect(pg.locator("#plan-actual .status")).to_have_text("Prueba gratuita")
        expect(pg.locator(".aviso-demo")).to_contain_text("ningún cobro es real")
        pg.click("[data-usar-tarjeta='4242 4242 4242 4242']")
        pg.click("#tj-guardar")
        expect(pg.locator("#plan-tarjeta-guardada")).to_contain_text("Terminada en 4242")
        self.assertEqual(pg.input_value("#tj-numero"), "", "el numero de la tarjeta no debe quedarse en la pantalla")
        pg.click("[data-plan-elegir='inicio']")
        pg.locator(".modal-fondo button:has-text('Pagar y suscribirme')").click()
        expect(pg.locator("#plan-actual .status")).to_have_text("Activa")
        expect(pg.locator("#tabla-facturas")).to_contain_text("APTO-")
        expect(pg.locator("#tabla-facturas")).to_contain_text("Pagada")

    def test_07_un_cobro_rechazado_avisa_y_despues_deja_la_cuenta_en_solo_lectura(self):
        pg, _ = self.entrar(self.contexto(), self.correo)
        pg.goto(BASE + "/empresa.html#plan")
        expect(pg.locator("#plan-actual .status")).to_have_text("Activa")
        pg.click("[data-usar-tarjeta='4000 0000 0000 9995']")
        pg.click("#tj-guardar")
        expect(pg.locator("#plan-tarjeta-guardada")).to_contain_text("Terminada en 9995")
        self.simular(31)  # la renovacion falla: fondos insuficientes
        pg.goto(BASE + "/dashboard.html")
        expect(pg.locator("#aviso-plan")).to_contain_text("No se pudo cobrar")
        self.simular(4)  # se acaban los 3 dias de gracia
        pg.goto(BASE + "/expediente-nuevo.html")
        expect(pg.locator("#aviso-plan")).to_contain_text("solo lectura")
        pg.fill("#proyecto", "No debe crearse")
        pg.fill("#promotor", "Nadie")
        pg.click("#btnGuardar")
        expect(pg.locator(".toast.error")).to_contain_text("solo puede consultar")
        # lo ya cargado sigue a la vista
        pg.goto(BASE + "/expedientes.html")
        expect(pg.locator("body")).to_contain_text("Planta Solar E2E")

    def test_08_corregir_la_tarjeta_devuelve_la_cuenta_al_trabajo(self):
        pg, _ = self.entrar(self.contexto(), self.correo)
        pg.goto(BASE + "/empresa.html#plan")
        expect(pg.locator("#plan-actual .status")).to_have_text("Solo lectura")
        pg.click("[data-usar-tarjeta='5555 5555 5555 4444']")
        pg.click("#tj-guardar")
        expect(pg.locator("#plan-tarjeta-guardada")).to_contain_text("Terminada en 4444")
        pg.click("[data-plan-elegir='profesional']")
        pg.locator(".modal-fondo button:has-text('Pagar y suscribirme')").click()
        expect(pg.locator("#plan-actual .status")).to_have_text("Activa")
        pg.goto(BASE + "/dashboard.html")
        pg.wait_for_load_state("networkidle")
        expect(pg.locator("#aviso-plan")).to_have_count(0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
